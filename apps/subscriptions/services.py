"""Subscription business rules live here and nowhere else."""
import calendar
from datetime import date

from django.db import transaction
from django.utils import timezone

from apps.academics.models import ExaminationPeriod, ProgressionRule

from .models import StudentSubscription


def add_months(d: date, months: int) -> date:
    month_index = d.month - 1 + months
    year, month = d.year + month_index // 12, month_index % 12 + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def current_exam_period(level, today=None):
    """The period a student of this level is working towards: the earliest one not yet over."""
    today = today or timezone.localdate()
    return ExaminationPeriod.objects.filter(level=level, ends_on__gte=today).order_by("ends_on").first()


def compute_access_end(level, months, start, today=None):
    """Access ends at the term end, capped at the final day of the exam period (inclusive).

    Returns (ends_on, capped). Returns (None, False) if no exam period is configured,
    in which case no subscription can be sold for this level.
    """
    period = current_exam_period(level, today or start)
    if period is None:
        return None, False
    term_end = add_months(start, months)
    if term_end > period.ends_on:
        return period.ends_on, True
    return term_end, False


def can_sell(plan, today=None):
    today = today or timezone.localdate()
    ends, _ = compute_access_end(plan.level, plan.months, today, today)
    return ends is not None and ends >= today


def get_current_subscription(user, today=None):
    today = today or timezone.localdate()
    return (
        StudentSubscription.objects.filter(user=user, status=StudentSubscription.Status.ACTIVE, starts_on__lte=today, ends_on__gte=today)
        .select_related("plan__level")
        .order_by("-ends_on")
        .first()
    )


def has_active_subscription(user, today=None):
    profile = getattr(user, "profile", None)
    if profile is None:
        return False
    sub = get_current_subscription(user, today)
    return sub is not None and sub.plan.level_id == profile.level_id


@transaction.atomic
def activate_subscription(subscription, today=None):
    """Idempotent: activating an already-active subscription changes nothing."""
    subscription = StudentSubscription.objects.select_for_update().select_related("plan__level").get(pk=subscription.pk)
    if subscription.status == StudentSubscription.Status.ACTIVE:
        return subscription
    today = today or timezone.localdate()
    existing = get_current_subscription(subscription.user, today)
    start = existing.ends_on if existing and existing.plan.level_id == subscription.plan.level_id else today
    ends_on, _ = compute_access_end(subscription.plan.level, subscription.plan.months, start, today)
    if ends_on is None:
        raise ValueError("No examination period is configured for this level.")
    subscription.status = StudentSubscription.Status.ACTIVE
    subscription.starts_on = today
    subscription.ends_on = ends_on
    subscription.activated_at = timezone.now()
    subscription.save()
    return subscription


def expire_due(today=None):
    today = today or timezone.localdate()
    return StudentSubscription.objects.filter(status=StudentSubscription.Status.ACTIVE, ends_on__lt=today).update(
        status=StudentSubscription.Status.EXPIRED
    )


def upgrade_offer(user, today=None):
    """A ProgressionRule to show the student, once their level's examination period has ended."""
    profile = getattr(user, "profile", None)
    if profile is None:
        return None
    today = today or timezone.localdate()
    if ExaminationPeriod.objects.filter(level=profile.level, ends_on__lt=today).exists() and not current_exam_period(profile.level, today):
        return ProgressionRule.objects.filter(from_level=profile.level, is_active=True, to_level__is_active=True).select_related("to_level").first()
    return None
