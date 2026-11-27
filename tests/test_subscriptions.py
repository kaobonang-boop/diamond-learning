from datetime import date, timedelta
from unittest import mock

from django.core import mail
from django.core.management import call_command

from apps.academics.models import ExaminationPeriod
from apps.subscriptions.models import StudentSubscription
from apps.subscriptions.services import (activate_subscription, add_months, compute_access_end, expire_due, has_active_subscription, upgrade_offer)

from .base import DiamondTestCase


class AccessEndTests(DiamondTestCase):
    def test_add_months_clamps_day(self):
        self.assertEqual(add_months(date(2026, 1, 31), 1), date(2026, 2, 28))
        self.assertEqual(add_months(date(2026, 12, 15), 1), date(2027, 1, 15))

    def test_term_shorter_than_period_is_not_capped(self):
        ends, capped = compute_access_end(self.jce, 1, self.today)
        self.assertFalse(capped)
        self.assertLess(ends, self.period_end)

    def test_term_past_period_end_is_capped_inclusive(self):
        ends, capped = compute_access_end(self.jce, 6, self.today)
        self.assertEqual((ends, capped), (self.period_end, True))

    def test_no_period_means_nothing_to_sell(self):
        ExaminationPeriod.objects.filter(level=self.jce).delete()
        self.assertEqual(compute_access_end(self.jce, 1, self.today), (None, False))

    def test_activation_caps_and_is_idempotent(self):
        plan = self.jce_plan
        plan.months = 12
        plan.save()
        sub = StudentSubscription.objects.create(user=self.student, plan=plan)
        a = activate_subscription(sub)
        self.assertEqual(a.ends_on, self.period_end)
        stamp = a.activated_at
        b = activate_subscription(sub)
        self.assertEqual(b.activated_at, stamp)

    def test_access_follows_dates_and_level(self):
        sub = StudentSubscription.objects.create(user=self.student, plan=self.jce_plan)
        self.assertFalse(has_active_subscription(self.student))
        sub = activate_subscription(sub)
        self.assertTrue(has_active_subscription(self.student))
        self.assertTrue(has_active_subscription(self.student, today=sub.ends_on))
        self.assertFalse(has_active_subscription(self.student, today=sub.ends_on + timedelta(days=1)))

    def test_expire_and_notice_commands(self):
        sub = StudentSubscription.objects.create(user=self.student, plan=self.jce_plan)
        activate_subscription(sub)
        StudentSubscription.objects.filter(pk=sub.pk).update(ends_on=self.today + timedelta(days=3))
        call_command("expire_subscriptions")
        call_command("expire_subscriptions")  # second run must not email again
        self.assertEqual(len(mail.outbox), 1)
        StudentSubscription.objects.filter(pk=sub.pk).update(ends_on=self.today - timedelta(days=1))
        self.assertEqual(expire_due(), 1)
        sub.refresh_from_db()
        self.assertEqual(sub.status, "expired")

    def test_upgrade_offer_only_after_period_ends(self):
        self.assertIsNone(upgrade_offer(self.student))
        ExaminationPeriod.objects.filter(level=self.jce).update(ends_on=self.today - timedelta(days=1), starts_on=self.today - timedelta(days=30))
        offer = upgrade_offer(self.student)
        self.assertEqual(offer.to_level, self.bgcse)
        self.assertIsNone(upgrade_offer(self.other))  # BGCSE has no rule


class UpgradePurchaseTests(DiamondTestCase):
    def test_paying_for_bgcse_after_jce_period_moves_student_up(self):
        from apps.payments.services import create_pending_purchase, finalize
        from apps.payments.providers import VerifyResult
        ExaminationPeriod.objects.filter(level=self.jce).update(ends_on=self.today - timedelta(days=1), starts_on=self.today - timedelta(days=30))
        txn = create_pending_purchase(self.student, self.bgcse_plan, "sandbox")
        finalize(txn.pk, VerifyResult(status="succeeded", amount=txn.amount, currency="BWP"))
        self.student.profile.refresh_from_db()
        self.assertEqual(self.student.profile.level, self.bgcse)
        self.assertTrue(has_active_subscription(self.student))

    def test_cannot_buy_other_level_plan_before_period_ends(self):
        from apps.payments.services import PurchaseError, create_pending_purchase
        with self.assertRaises(PurchaseError):
            create_pending_purchase(self.student, self.bgcse_plan, "sandbox")
        self.assertFalse(StudentSubscription.objects.filter(user=self.student).exists())
