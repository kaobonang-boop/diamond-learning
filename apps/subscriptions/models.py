from django.conf import settings
from django.db import models
from django.utils import timezone


class SubscriptionPlan(models.Model):
    level = models.ForeignKey("academics.ExamLevel", on_delete=models.PROTECT, related_name="plans")
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=240, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    months = models.PositiveSmallIntegerField(default=1, help_text="How many months one payment buys.")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["level__order", "price"]
        constraints = [
            models.CheckConstraint(condition=models.Q(price__gte=0), name="plan_price_not_negative"),
            models.CheckConstraint(condition=models.Q(months__gte=1), name="plan_at_least_one_month"),
        ]

    def __str__(self):
        return f"{self.level.code}: {self.name}"


class StudentSubscription(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Awaiting payment"
        ACTIVE = "active", "Active"
        EXPIRED = "expired", "Expired"
        CANCELLED = "cancelled", "Cancelled"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subscriptions")
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT, related_name="subscriptions")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING, db_index=True)
    starts_on = models.DateField(null=True, blank=True)
    ends_on = models.DateField(null=True, blank=True)
    activated_at = models.DateTimeField(null=True, blank=True)
    expiry_notice_sent_on = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "status", "ends_on"], name="sub_user_status_end_idx")]

    def __str__(self):
        return f"{self.user.email} {self.plan} ({self.status})"

    @property
    def level(self):
        return self.plan.level

    def is_current(self, today=None):
        today = today or timezone.localdate()
        return (
            self.status == self.Status.ACTIVE
            and self.starts_on is not None
            and self.ends_on is not None
            and self.starts_on <= today <= self.ends_on
        )
