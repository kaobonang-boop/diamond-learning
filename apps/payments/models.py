import uuid

from django.conf import settings
from django.db import models


class PaymentTransaction(models.Model):
    """One attempt to pay. No card data is ever stored: only the provider's reference."""

    class Status(models.TextChoices):
        INITIATED = "initiated", "Started"
        SUCCEEDED = "succeeded", "Paid"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="payments")
    subscription = models.ForeignKey(
        "subscriptions.StudentSubscription", on_delete=models.PROTECT, related_name="payments"
    )
    provider = models.CharField(max_length=30)
    provider_reference = models.CharField(max_length=120, blank=True, db_index=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default="BWP")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.INITIATED, db_index=True)
    failure_reason = models.CharField(max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "provider_reference"],
                condition=~models.Q(provider_reference=""),
                name="unique_provider_reference",
            )
        ]

    def __str__(self):
        return f"{self.provider} {self.amount} {self.currency} ({self.status})"


class WebhookEvent(models.Model):
    """Every webhook received, so a repeated delivery is applied once."""

    provider = models.CharField(max_length=30)
    event_id = models.CharField(max_length=120)
    signature_valid = models.BooleanField(default=False)
    payload = models.JSONField(default=dict)
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["provider", "event_id"], name="unique_webhook_event")]
