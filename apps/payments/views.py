import hashlib
import hmac
import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django_ratelimit.decorators import ratelimit
from django.conf import settings

from apps.subscriptions.models import SubscriptionPlan

from .models import PaymentTransaction, WebhookEvent
from .providers import ProviderError, VerifyResult, get_provider, sandbox_enabled
from .services import PurchaseError, create_pending_purchase, finalize, start_checkout


@login_required
@require_POST
@ratelimit(key="user", rate="10/h", block=True)
def checkout(request, plan_id):
    if not request.user.is_student:
        raise Http404
    plan = get_object_or_404(SubscriptionPlan, pk=plan_id, is_active=True)
    try:
        txn = create_pending_purchase(request.user, plan)
        return redirect(start_checkout(txn, request))
    except PurchaseError as exc:
        messages.error(request, str(exc))
    except ProviderError:
        messages.error(request, "We could not start the payment. Nothing was charged. Please try again shortly.")
    return redirect("subscriptions:overview")


@login_required
def payment_return(request, pk):
    """The student's browser comes back here. We ask the provider what happened; we never trust the URL."""
    txn = get_object_or_404(PaymentTransaction, pk=pk, user=request.user)
    try:
        result = get_provider(txn.provider).verify(txn, request.GET)
        txn = finalize(txn.pk, result)
    except ProviderError:
        messages.warning(request, "We could not confirm your payment yet. If you were charged, your access will switch on automatically once confirmed.")
        return redirect("subscriptions:overview")
    if txn.status == PaymentTransaction.Status.SUCCEEDED:
        messages.success(request, "Payment received. Your subscription is active.")
    elif txn.status == PaymentTransaction.Status.INITIATED:
        messages.warning(request, "Your payment is still being processed. Please check back in a few minutes.")
    else:
        messages.error(request, "The payment did not go through. You have not been charged for a subscription.")
    return redirect("subscriptions:overview")


@login_required
def payment_cancelled(request, pk):
    txn = get_object_or_404(PaymentTransaction, pk=pk, user=request.user)
    finalize(txn.pk, VerifyResult(status="cancelled"))
    messages.warning(request, "Payment cancelled. You have not been charged.")
    return redirect("subscriptions:overview")


@login_required
def sandbox(request, pk):
    if not sandbox_enabled():
        raise Http404
    txn = get_object_or_404(PaymentTransaction, pk=pk, user=request.user, provider="sandbox")
    if request.method == "POST":
        outcome = request.POST.get("outcome")
        res = VerifyResult(status="succeeded", reference=txn.provider_reference, amount=txn.amount, currency=txn.currency) if outcome == "pay" else VerifyResult(status="failed", reason="Declined in sandbox.")
        finalize(txn.pk, res)
        return redirect("payments:return", pk=txn.pk)
    return render(request, "payments/sandbox.html", {"txn": txn})


def _valid_signature(body: bytes, header: str) -> bool:
    secret = settings.PAYMENT_WEBHOOK_SECRET
    if not secret or not header:
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.strip().lower())


@csrf_exempt
@require_POST
def webhook(request, provider):
    """Signed server-to-server notifications. Unsigned or badly signed requests change nothing."""
    body = request.body
    if not _valid_signature(body, request.headers.get("X-Signature", "")):
        return HttpResponse(status=401)
    try:
        data = json.loads(body)
        event_id, reference, status = str(data["event_id"]), str(data["reference"]), str(data["status"])
    except (ValueError, KeyError, TypeError):
        return HttpResponseBadRequest()
    event, created = WebhookEvent.objects.get_or_create(provider=provider, event_id=event_id, defaults={"signature_valid": True, "payload": data})
    if not created and event.processed_at:
        return HttpResponse(status=200)  # a repeat delivery: already applied
    txn = PaymentTransaction.objects.filter(provider=provider, provider_reference=reference).first()
    if txn is None:
        return HttpResponse(status=202)
    from decimal import Decimal, InvalidOperation
    try:
        amount = Decimal(str(data["amount"])) if "amount" in data else None
    except InvalidOperation:
        return HttpResponseBadRequest()
    finalize(txn.pk, VerifyResult(status={"paid": "succeeded", "succeeded": "succeeded", "cancelled": "cancelled"}.get(status, "failed"),
                                   reference=reference, amount=amount, currency=str(data.get("currency", "")).upper(), reason=str(data.get("reason", ""))[:240]))
    event.processed_at = timezone.now()
    event.save(update_fields=["processed_at"])
    return HttpResponse(status=200)
