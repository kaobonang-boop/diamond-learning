from django.conf import settings
from django.db import models


class StudentActivity(models.Model):
    """What a student actually did. The dashboard's activity feed reads only this."""

    class Action(models.TextChoices):
        LOGIN = "login", "Signed in"
        VIEW = "view", "Opened a resource"
        DOWNLOAD = "download", "Downloaded a resource"
        SAVE = "save", "Saved a resource"
        UNSAVE = "unsave", "Removed a saved resource"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="activities")
    action = models.CharField(max_length=12, choices=Action.choices)
    resource = models.ForeignKey("resources.Resource", on_delete=models.SET_NULL, null=True, blank=True, related_name="activities")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "student activities"
        indexes = [models.Index(fields=["user", "-created_at"], name="act_user_created_idx")]


class AuditLog(models.Model):
    """Important administrator actions: who did what, to what, when."""

    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="audit_entries")
    actor_email = models.CharField(max_length=254, blank=True)
    action = models.CharField(max_length=60)
    target_type = models.CharField(max_length=60, blank=True)
    target_id = models.CharField(max_length=64, blank=True)
    detail = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
