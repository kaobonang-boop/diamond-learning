from django.db import transaction
from django.utils import timezone

from apps.academics.models import ProgressionRule
from apps.subscriptions.models import StudentSubscription
from apps.subscriptions.services import activate_subscription, can_sell, upgrade_offer

from .models import PaymentTransaction
from .providers import ProviderError, VerifyResult, get_provider


class PurchaseError(Exception):
    pass


def plans_open_to(user):
    """Plans the student may buy: their own level's, plus the next level's once an upgrade is offered."""
    from apps.subscriptions.models import SubscriptionPlan

    level = user.profile.level
    levels = [level.pk]
    offer = upgrade_offer(user)
    if offer:
        levels.append(offer.to_level_id)
    return [p for p in SubscriptionPlan.objects.filter(is_active=True, level_id__in=levels).select_related("level") if can_sell(p)], offer


@transaction.atomic
def create_pending_purchase(user, plan, provider_name=None):
    allowed, _ = plans_open_to(user)
    if plan.pk not in {p.pk for p in allowed}:
        raise PurchaseError("That plan is not available for your level right now.")
    sub = StudentSubscription.objects.create(user=user, plan=plan)
    provider = get_provider(provider_name)
    txn = PaymentTransaction.objects.create(user=user, subscription=sub, provider=provider.name, amount=plan.price, currency="BWP")
    return txn


def start_checkout(txn, request):
    provider = get_provider(txn.provider)
    try:
        return provider.start(txn, request)
    except ProviderError:
        txn.status = PaymentTransaction.Status.FAILED
        txn.failure_reason = "Could not start payment."
        txn.save(update_fields=["status", "failure_reason"])
        raise


@transaction.atomic
def finalize(txn_id, result: VerifyResult):
    """Apply a verified outcome. Safe to call any number of times: a paid transaction is never paid twice."""
    txn = PaymentTransaction.objects.select_for_update().select_related("subscription__plan__level", "user").get(pk=txn_id)
    if txn.status in (PaymentTransaction.Status.SUCCEEDED, PaymentTransaction.Status.CANCELLED):
        return txn
    if result.status == "pending":
        return txn
    if result.status == "succeeded":
        if result.amount is not None and result.amount != txn.amount:
            txn.status, txn.failure_reason = PaymentTransaction.Status.FAILED, "Amount did not match."
        elif result.currency and result.currency != txn.currency:
            txn.status, txn.failure_reason = PaymentTransaction.Status.FAILED, "Currency did not match."
        else:
            txn.status = PaymentTransaction.Status.SUCCEEDED
            txn.verified_at = timezone.now()
            sub = activate_subscription(txn.subscription)
            _apply_level_change(txn.user, sub)
    elif result.status == "cancelled":
        txn.status = PaymentTransaction.Status.CANCELLED
        txn.subscription.status = StudentSubscription.Status.CANCELLED
        txn.subscription.save(update_fields=["status"])
    else:
        txn.status, txn.failure_reason = PaymentTransaction.Status.FAILED, result.reason[:240]
    txn.save()
    return txn


def _apply_level_change(user, subscription):
    """Paying for the next level's plan moves the student up, but only along an active progression rule."""
    profile = user.profile
    target = subscription.plan.level
    if target.pk != profile.level_id and ProgressionRule.objects.filter(from_level=profile.level, to_level=target, is_active=True).exists():
        profile.level = target
        profile.save(update_fields=["level", "updated_at"])
