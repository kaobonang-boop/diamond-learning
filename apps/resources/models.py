import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .storage import private_storage


def validate_pdf(upload):
    if upload.size > settings.MAX_DOCUMENT_BYTES:
        limit = settings.MAX_DOCUMENT_BYTES // (1024 * 1024)
        raise ValidationError(f"This file is too large. The limit is {limit} MB.")
    head = upload.read(5)
    upload.seek(0)
    if head != b"%PDF-":
        raise ValidationError("Only PDF files can be uploaded.")


def validate_video(upload):
    limit = getattr(settings, "MAX_VIDEO_BYTES", 300 * 1024 * 1024)
    if upload.size > limit:
        raise ValidationError(f"This video is too large. The limit is {limit // (1024 * 1024)} MB.")
    head = upload.read(12)
    upload.seek(0)
    if head[4:8] != b"ftyp":
        raise ValidationError("Only MP4 videos can be uploaded.")


def video_path(instance, filename):
    return f"{instance.subject.level.code.lower()}/video/{instance.pk}.mp4"


def document_path(instance, filename):
    # The student never sees this path and the original filename is not used.
    return f"{instance.subject.level.code.lower()}/{instance.pk}.pdf"


class ResourceType(models.Model):
    code = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    order = models.PositiveSmallIntegerField(default=0)
    is_paper_related = models.BooleanField(
        default=False, help_text="Question papers, mark schemes and examiner reports belong to a paper."
    )

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name


class Topic(models.Model):
    """A numbered topic within a subject. The first FREE_TOPIC_COUNT topics are free; the rest need a subscription."""

    subject = models.ForeignKey("academics.Subject", on_delete=models.CASCADE, related_name="topics")
    number = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=160)

    class Meta:
        ordering = ["subject", "number"]
        constraints = [models.UniqueConstraint(fields=["subject", "number"], name="unique_topic_number_per_subject")]

    def __str__(self):
        return f"Topic {self.number}: {self.title}"

    @property
    def is_free(self):
        return self.number <= settings.FREE_TOPIC_COUNT


class Resource(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    subject = models.ForeignKey("academics.Subject", on_delete=models.PROTECT, related_name="resources")
    paper = models.ForeignKey("academics.Paper", on_delete=models.SET_NULL, null=True, blank=True, related_name="resources")
    year = models.ForeignKey("academics.AcademicYear", on_delete=models.PROTECT, null=True, blank=True, related_name="resources")
    resource_type = models.ForeignKey(ResourceType, on_delete=models.PROTECT, related_name="resources")
    topic = models.ForeignKey(Topic, on_delete=models.SET_NULL, null=True, blank=True, related_name="resources")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    file = models.FileField(upload_to=document_path, storage=private_storage, validators=[validate_pdf], blank=True)
    video_file = models.FileField(upload_to=video_path, storage=private_storage, validators=[validate_video], blank=True,
                                  help_text="A hosted MP4. Streamed only to students who may open it; never downloadable.")
    video_url = models.URLField(blank=True, help_text="For video lectures: the YouTube or Vimeo link (use the share link).")
    file_size = models.PositiveBigIntegerField(default=0, editable=False)
    is_published = models.BooleanField(default=False)
    is_free = models.BooleanField(
        default=False, help_text="Free for every student at this level, without a subscription."
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="uploaded_resources"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-year__year", "subject__name", "title"]
        indexes = [
            models.Index(fields=["subject", "year"], name="res_subject_year_idx"),
            models.Index(fields=["is_published", "-created_at"], name="res_pub_created_idx"),
        ]

    def __str__(self):
        return self.title

    @property
    def level(self):
        return self.subject.level

    @property
    def paper_number(self):
        return self.paper.number if self.paper_id else None

    @property
    def file_format(self):
        return "Video" if self.is_video else "PDF"

    @property
    def is_video(self):
        return bool(self.video_file or self.video_url) and not self.file

    @property
    def is_hosted_video(self):
        return bool(self.video_file) and not self.file

    @property
    def is_open_to_all(self):
        """Free by flag, or because it sits in one of the free topics."""
        return self.is_free or (self.topic_id is not None and self.topic.is_free)

    @property
    def embed_url(self):
        """A privacy-friendly embeddable address for a YouTube or Vimeo share link, or "" if unrecognised."""
        import re
        u = self.video_url or ""
        m = re.search(r"(?:youtu\.be/|youtube\.com/(?:watch\?(?:.*&)?v=|embed/|shorts/))([\w-]{11})", u)
        if m:
            return f"https://www.youtube-nocookie.com/embed/{m.group(1)}?rel=0"
        m = re.search(r"vimeo\.com/(?:video/)?(\d+)", u)
        return f"https://player.vimeo.com/video/{m.group(1)}" if m else ""

    def clean(self):
        if self.paper_id and self.subject_id and self.paper.subject_id != self.subject_id:
            raise ValidationError({"paper": "This paper belongs to a different subject."})
        if self.topic_id and self.subject_id and self.topic.subject_id != self.subject_id:
            raise ValidationError({"topic": "This topic belongs to a different subject."})
        if not self.file and not self.video_url and not self.video_file:
            raise ValidationError("Add a PDF file, or a video for a video lecture.")

    def save(self, *args, **kwargs):
        if self.paper_id:
            self.year_id = self.paper.year_id  # a paper's year is the resource's year
        if self.file and hasattr(self.file, "size"):
            try:
                self.file_size = self.file.size
            except (OSError, ValueError):
                pass
        super().save(*args, **kwargs)


@receiver(post_delete, sender=Resource)
def delete_stored_file(sender, instance, **kwargs):
    for f in (instance.file, instance.video_file):
        if f:
            f.delete(save=False)


class SavedResource(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_resources")
    resource = models.ForeignKey(Resource, on_delete=models.CASCADE, related_name="saves")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "resource"], name="unique_saved_resource")]


class RecentlyViewedResource(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recent_resources")
    resource = models.ForeignKey(Resource, on_delete=models.CASCADE, related_name="views")
    view_count = models.PositiveIntegerField(default=1)
    last_viewed_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-last_viewed_at"]
        constraints = [models.UniqueConstraint(fields=["user", "resource"], name="unique_recent_resource")]
