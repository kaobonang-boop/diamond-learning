"""Run daily (cron). Marks lapsed subscriptions expired and emails a one-off 7-day expiry notice."""
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.subscriptions.models import StudentSubscription
from apps.subscriptions.services import expire_due


class Command(BaseCommand):
    help = "Expire lapsed subscriptions and send expiry reminders."

    def handle(self, *args, **opts):
        today = timezone.localdate()
        expired = expire_due(today)
        due = StudentSubscription.objects.filter(
            status=StudentSubscription.Status.ACTIVE, ends_on__gte=today, ends_on__lte=today + timedelta(days=7), expiry_notice_sent_on__isnull=True
        ).select_related("user", "plan__level")
        sent = 0
        for sub in due:
            send_mail(
                "Your Diamond Learning access ends soon",
                f"Hello {sub.user.get_short_name()},\n\nYour {sub.plan.level.code} access ends on {sub.ends_on:%d %B %Y}.\n\nDiamond Learning",
                settings.DEFAULT_FROM_EMAIL, [sub.user.email], fail_silently=True,
            )
            sub.expiry_notice_sent_on = today
            sub.save(update_fields=["expiry_notice_sent_on"])
            sent += 1
        self.stdout.write(f"expired={expired} notices={sent}")
