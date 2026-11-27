import hashlib
import hmac
import json
from decimal import Decimal
from unittest import mock
from xml.etree import ElementTree as ET

from django.test import override_settings
from django.urls import reverse

from apps.payments.models import PaymentTransaction, WebhookEvent
from apps.payments.providers import DpoProvider, ProviderError, VerifyResult
from apps.payments.services import create_pending_purchase, finalize
from apps.subscriptions.services import has_active_subscription

from .base import DiamondTestCase


def sign(body: bytes, secret="test-secret"):
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


class CheckoutFlowTests(DiamondTestCase):
    def test_checkout_sandbox_end_to_end(self):
        self.login(self.student)
        r = self.client.post(reverse("payments:checkout", args=[self.jce_plan.pk]))
        txn = PaymentTransaction.objects.get()
        self.assertEqual((txn.amount, txn.status), (Decimal("50.00"), "initiated"))
        self.assertRedirects(r, "http://testserver" + reverse("payments:sandbox", args=[txn.pk]), fetch_redirect_response=False)
        # Coming back to the return URL without paying must not grant access.
        self.client.get(reverse("payments:return", args=[txn.pk]) + "?status=paid&paid=1")
        self.assertFalse(has_active_subscription(self.student))
        self.client.post(reverse("payments:sandbox", args=[txn.pk]), {"outcome": "pay"})
        txn.refresh_from_db()
        self.assertEqual(txn.status, "succeeded")
        self.assertTrue(has_active_subscription(self.student))

    def test_failed_payment_grants_nothing(self):
        self.login(self.student)
        self.client.post(reverse("payments:checkout", args=[self.jce_plan.pk]))
        txn = PaymentTransaction.objects.get()
        self.client.post(reverse("payments:sandbox", args=[txn.pk]), {"outcome": "fail"})
        txn.refresh_from_db()
        self.assertEqual(txn.status, "failed")
        self.assertFalse(has_active_subscription(self.student))

    def test_sandbox_unavailable_when_disabled(self):
        self.login(self.student)
        with override_settings(PAYMENT_SANDBOX_ENABLED=False, DEBUG=False):
            self.client.post(reverse("payments:checkout", args=[self.jce_plan.pk]))
            txn = PaymentTransaction.objects.get()
            self.assertEqual(txn.status, "failed")
            self.assertEqual(self.client.post(reverse("payments:sandbox", args=[txn.pk]), {"outcome": "pay"}).status_code, 404)
        self.assertFalse(has_active_subscription(self.student))

    def test_other_users_cannot_touch_my_transaction(self):
        txn = create_pending_purchase(self.student, self.jce_plan, "sandbox")
        self.login(self.other)
        self.assertEqual(self.client.get(reverse("payments:return", args=[txn.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("payments:sandbox", args=[txn.pk]), {"outcome": "pay"}).status_code, 404)

    def test_amount_mismatch_rejected(self):
        txn = create_pending_purchase(self.student, self.jce_plan, "sandbox")
        finalize(txn.pk, VerifyResult(status="succeeded", amount=Decimal("1.00"), currency="BWP"))
        txn.refresh_from_db()
        self.assertEqual((txn.status, txn.failure_reason), ("failed", "Amount did not match."))
        self.assertFalse(has_active_subscription(self.student))

    def test_finalize_is_idempotent(self):
        txn = create_pending_purchase(self.student, self.jce_plan, "sandbox")
        ok = VerifyResult(status="succeeded", amount=txn.amount, currency="BWP")
        finalize(txn.pk, ok)
        finalize(txn.pk, ok)
        self.assertEqual(self.student.subscriptions.filter(status="active").count(), 1)
        # A later failure report cannot undo a confirmed payment.
        finalize(txn.pk, VerifyResult(status="failed", reason="late"))
        txn.refresh_from_db()
        self.assertEqual(txn.status, "succeeded")


class WebhookTests(DiamondTestCase):
    def post(self, payload, sig=None):
        body = json.dumps(payload).encode()
        return self.client.post(reverse("payments:webhook", args=["sandbox"]), body, content_type="application/json",
                                headers={"X-Signature": sign(body) if sig is None else sig})

    def setUp(self):
        self.txn = create_pending_purchase(self.student, self.jce_plan, "sandbox")
        self.txn.provider_reference = "ref-1"
        self.txn.save()
        self.payload = {"event_id": "e1", "reference": "ref-1", "status": "paid", "amount": "50.00", "currency": "BWP"}

    def test_unsigned_and_badly_signed_rejected(self):
        self.assertEqual(self.post(self.payload, sig="").status_code, 401)
        self.assertEqual(self.post(self.payload, sig="deadbeef").status_code, 401)
        self.assertFalse(has_active_subscription(self.student))
        self.assertEqual(WebhookEvent.objects.count(), 0)

    def test_no_secret_configured_rejects_everything(self):
        with override_settings(PAYMENT_WEBHOOK_SECRET=""):
            self.assertEqual(self.post(self.payload).status_code, 401)

    def test_valid_signature_activates_and_replay_is_harmless(self):
        self.assertEqual(self.post(self.payload).status_code, 200)
        self.assertTrue(has_active_subscription(self.student))
        self.assertEqual(self.post(self.payload).status_code, 200)
        self.assertEqual(WebhookEvent.objects.count(), 1)
        self.assertEqual(self.student.subscriptions.filter(status="active").count(), 1)

    def test_wrong_amount_does_not_activate(self):
        self.post({**self.payload, "amount": "5.00"})
        self.assertFalse(has_active_subscription(self.student))

    def test_malformed_body(self):
        body = b"not json"
        r = self.client.post(reverse("payments:webhook", args=["sandbox"]), body, content_type="application/json", headers={"X-Signature": sign(body)})
        self.assertEqual(r.status_code, 400)

    def test_unknown_reference_accepted_but_ignored(self):
        self.assertEqual(self.post({**self.payload, "reference": "nope", "event_id": "e9"}).status_code, 202)


@override_settings(DPO_COMPANY_TOKEN="tok", DPO_SERVICE_TYPE="123")
class DpoProviderTests(DiamondTestCase):
    def xml(self, **fields):
        root = ET.Element("API3G")
        for k, v in fields.items():
            ET.SubElement(root, k).text = v
        from defusedxml import ElementTree as DET
        return DET.fromstring(ET.tostring(root))

    def txn(self):
        return create_pending_purchase(self.student, self.jce_plan, "dpo")

    def test_start_sends_expected_request_and_returns_pay_url(self):
        txn = self.txn()
        req = mock.Mock(build_absolute_uri=lambda p: "https://testserver" + p)
        with mock.patch.object(DpoProvider, "_post", return_value=self.xml(Result="000", TransToken="TOK-1")) as post:
            url = DpoProvider().start(txn, req)
        sent = post.call_args[0][0]
        self.assertIn("<Request>createToken</Request>", sent)
        self.assertIn("<PaymentAmount>50.00</PaymentAmount>", sent)
        self.assertIn("<PaymentCurrency>BWP</PaymentCurrency>", sent)
        self.assertTrue(url.endswith("?ID=TOK-1"))
        txn.refresh_from_db()
        self.assertEqual(txn.provider_reference, "TOK-1")

    def test_start_failure_raises(self):
        txn = self.txn()
        req = mock.Mock(build_absolute_uri=lambda p: p)
        with mock.patch.object(DpoProvider, "_post", return_value=self.xml(Result="802")):
            with self.assertRaises(ProviderError):
                DpoProvider().start(txn, req)

    def test_unconfigured_raises(self):
        txn = self.txn()
        with override_settings(DPO_COMPANY_TOKEN=""):
            with self.assertRaises(ProviderError):
                DpoProvider().start(txn, mock.Mock(build_absolute_uri=lambda p: p))

    n = 0

    def verify(self, **fields):
        DpoProviderTests.n += 1
        txn = self.txn()
        txn.provider_reference = f"TOK-V{DpoProviderTests.n}"
        txn.save()
        with mock.patch.object(DpoProvider, "_post", return_value=self.xml(**fields)):
            return txn, DpoProvider().verify(txn, {})

    def test_verify_paid_then_finalize(self):
        txn, res = self.verify(Result="000", TransactionAmount="50.00", TransactionCurrency="BWP")
        self.assertEqual(res.status, "succeeded")
        finalize(txn.pk, res)
        self.assertTrue(has_active_subscription(self.student))

    def test_verify_amount_tampering_caught_at_finalize(self):
        txn, res = self.verify(Result="000", TransactionAmount="1.00", TransactionCurrency="BWP")
        finalize(txn.pk, res)
        self.assertFalse(has_active_subscription(self.student))

    def test_verify_other_outcomes(self):
        self.assertEqual(self.verify(Result="900")[1].status, "pending")
        self.assertEqual(self.verify(Result="901", ResultExplanation="Declined")[1].status, "failed")
        self.assertEqual(self.verify(Result="904")[1].status, "cancelled")

    def test_return_url_params_are_ignored_for_dpo(self):
        txn = self.txn()
        txn.provider_reference = "TOK-1"
        txn.save()
        self.login(self.student)
        with mock.patch.object(DpoProvider, "_post", return_value=self.xml(Result="900")):
            self.client.get(reverse("payments:return", args=[txn.pk]) + "?TransactionToken=TOK-1&CCDapproval=1")
        self.assertFalse(has_active_subscription(self.student))
