"""Payment providers behind one interface.

A provider can do two things: start a payment (returns a URL to send the student to)
and verify one (asks the provider, server to server, what really happened).
The browser's redirect parameters are never trusted as proof of payment.
"""
import urllib.error
import urllib.request
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from xml.sax.saxutils import escape

from defusedxml import ElementTree as ET
from django.conf import settings
from django.urls import reverse


class ProviderError(Exception):
    pass


@dataclass
class VerifyResult:
    status: str  # "succeeded" | "failed" | "cancelled" | "pending"
    reference: str = ""
    amount: Decimal | None = None
    currency: str = ""
    reason: str = ""


def sandbox_enabled():
    return settings.DEBUG or getattr(settings, "PAYMENT_SANDBOX_ENABLED", False)


class SandboxProvider:
    """For development and tests only. Refuses to run unless sandbox is explicitly enabled."""

    name = "sandbox"

    def start(self, txn, request):
        if not sandbox_enabled():
            raise ProviderError("The sandbox payment provider is disabled.")
        txn.provider_reference = f"sbx-{txn.pk}"
        txn.save(update_fields=["provider_reference"])
        return request.build_absolute_uri(reverse("payments:sandbox", args=[txn.pk]))

    def verify(self, txn, params):
        # The sandbox has no remote system to ask; its outcome is set by the sandbox page itself.
        return VerifyResult(status="pending", reference=txn.provider_reference)


class DpoProvider:
    """DPO Pay (api v6). Credentials come from DPO when a merchant account is opened."""

    name = "dpo"
    timeout = 20

    def _post(self, xml):
        req = urllib.request.Request(
            settings.DPO_API_URL, data=xml.encode("utf-8"),
            headers={"Content-Type": "application/xml; charset=utf-8", "Accept": "application/xml"}, method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:  # noqa: S310 (fixed https URL from settings)
                return ET.fromstring(resp.read())
        except (urllib.error.URLError, TimeoutError, ET.ParseError) as exc:
            raise ProviderError("The payment provider could not be reached.") from exc

    def start(self, txn, request):
        if not settings.DPO_COMPANY_TOKEN or not settings.DPO_SERVICE_TYPE:
            raise ProviderError("DPO Pay is not configured.")
        back = request.build_absolute_uri(reverse("payments:cancelled", args=[txn.pk]))
        redirect = request.build_absolute_uri(reverse("payments:return", args=[txn.pk]))
        desc = escape(f"Diamond Learning {txn.subscription.plan.name}")[:120]
        xml = (
            '<?xml version="1.0" encoding="utf-8"?><API3G>'
            f"<CompanyToken>{escape(settings.DPO_COMPANY_TOKEN)}</CompanyToken><Request>createToken</Request>"
            f"<Transaction><PaymentAmount>{txn.amount:.2f}</PaymentAmount><PaymentCurrency>{escape(txn.currency)}</PaymentCurrency>"
            f"<CompanyRef>{txn.pk}</CompanyRef><RedirectURL>{escape(redirect)}</RedirectURL><BackURL>{escape(back)}</BackURL></Transaction>"
            f"<Services><Service><ServiceDescription>{desc}</ServiceDescription><ServiceType>{escape(settings.DPO_SERVICE_TYPE)}</ServiceType>"
            "<ServiceDate>" + txn.created_at.strftime("%Y/%m/%d %H:%M") + "</ServiceDate></Service></Services></API3G>"
        )
        root = self._post(xml)
        if (root.findtext("Result") or "") != "000" or not root.findtext("TransToken"):
            raise ProviderError(f"The payment provider declined to start the payment ({root.findtext('Result') or 'no result'}).")
        txn.provider_reference = root.findtext("TransToken")
        txn.save(update_fields=["provider_reference"])
        return f"{settings.DPO_PAY_URL}?ID={txn.provider_reference}"

    def verify(self, txn, params):
        if not txn.provider_reference:
            return VerifyResult(status="failed", reason="No provider reference.")
        xml = (
            '<?xml version="1.0" encoding="utf-8"?><API3G>'
            f"<CompanyToken>{escape(settings.DPO_COMPANY_TOKEN)}</CompanyToken><Request>verifyToken</Request>"
            f"<TransactionToken>{escape(txn.provider_reference)}</TransactionToken></API3G>"
        )
        root = self._post(xml)
        code = root.findtext("Result") or ""
        try:
            amount = Decimal(root.findtext("TransactionAmount") or "")
        except InvalidOperation:
            amount = None
        base = dict(reference=txn.provider_reference, amount=amount, currency=(root.findtext("TransactionCurrency") or "").upper())
        if code == "000":
            return VerifyResult(status="succeeded", **base)
        if code in ("001", "003", "005", "007", "900"):
            return VerifyResult(status="pending", reason=root.findtext("ResultExplanation") or code, **base)
        if code == "904":
            return VerifyResult(status="cancelled", reason="Cancelled.", **base)
        return VerifyResult(status="failed", reason=(root.findtext("ResultExplanation") or f"Code {code}")[:240], **base)


PROVIDERS = {"sandbox": SandboxProvider, "dpo": DpoProvider}


def get_provider(name=None):
    name = name or settings.PAYMENT_PROVIDER
    try:
        return PROVIDERS[name]()
    except KeyError:
        raise ProviderError(f"Unknown payment provider: {name}")
