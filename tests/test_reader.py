import io
import json
import tempfile
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from PIL import Image

from apps.resources.models import Resource, ResourceType, Topic
from apps.subscriptions.models import StudentSubscription
from apps.subscriptions.services import activate_subscription

from .base import PDF, DiamondTestCase

MP4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + bytes(range(256)) * 40  # 10,240+ bytes


class TopicAccessTests(DiamondTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.topics = {n: Topic.objects.create(subject=cls.maths_bgcse, number=n, title=f"Topic {n}") for n in (1, 3, 4)}
        cls.bg_student = cls.other

    def notes(self, n):
        r = self.make_resource(self.maths_bgcse, rtype="notes", title=f"Notes {n}")
        r.topic = self.topics[n]
        r.save()
        return r

    def open(self, r):
        return self.client.get(reverse("library:detail", args=[r.pk]))

    def test_first_three_topics_free_without_subscription(self):
        self.login(self.bg_student)
        for n in (1, 3):
            self.assertEqual(self.open(self.notes(n)).status_code, 200, n)

    def test_topic_four_needs_subscription(self):
        self.login(self.bg_student)
        r = self.notes(4)
        self.assertEqual(self.open(r).status_code, 403)
        self.assertEqual(self.client.get(reverse("library:page", args=[r.pk, 1])).status_code, 404)
        activate_subscription(StudentSubscription.objects.create(user=self.bg_student, plan=self.bgcse_plan))
        self.assertEqual(self.open(r).status_code, 200)
        self.assertEqual(self.client.get(reverse("library:page", args=[r.pk, 1])).status_code, 200)

    def test_free_topic_still_level_locked_and_draft_hidden(self):
        r = self.notes(1)
        self.login(self.student)  # a JCE student
        self.assertEqual(self.open(r).status_code, 404)
        r.is_published = False
        r.save()
        self.login(self.bg_student)
        self.assertEqual(self.open(r).status_code, 404)

    def test_topic_must_belong_to_subject(self):
        from django.core.exceptions import ValidationError
        r = self.notes(1)
        r.subject = self.maths_jce
        with self.assertRaises(ValidationError):
            r.full_clean(exclude=["file", "video_file"])

    def test_folder_groups_by_topic_and_labels_free(self):
        self.notes(1), self.notes(4)
        self.login(self.bg_student)
        r = self.client.get(reverse("library:folder", args=[self.maths_bgcse.pk, "notes"]))
        self.assertContains(r, "Topic 1 · Topic 1")
        self.assertContains(r, "Topic 4 · Topic 4")
        self.assertContains(r, "badge--ok")
        self.assertContains(r, "Locked")


class ProtectedReaderTests(DiamondTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.res = cls.make_resource(cls.maths_bgcse, rtype="notes", free=True, title="Protected notes")

    def test_reader_page_has_no_file_link_and_blocks_download(self):
        self.login(self.other)
        r = self.client.get(reverse("library:detail", args=[self.res.pk]))
        self.assertContains(r, "data-reader")
        self.assertNotContains(r, reverse("library:download", args=[self.res.pk]))
        self.assertNotContains(r, reverse("library:file", args=[self.res.pk]))
        self.assertContains(r, "bgcse@example.com")
        for name in ("library:file", "library:download"):
            self.assertEqual(self.client.get(reverse(name, args=[self.res.pk])).status_code, 404)

    def test_staff_can_still_fetch_original(self):
        self.login(self.staff)
        r = self.client.get(reverse("library:download", args=[self.res.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/pdf")

    def test_page_is_watermarked_per_student_jpeg(self):
        self.login(self.other)
        a = self.client.get(reverse("library:page", args=[self.res.pk, 1]))
        self.assertEqual(a["Content-Type"], "image/jpeg")
        self.assertIn("no-store", a["Cache-Control"])
        img = Image.open(io.BytesIO(a.content))
        self.assertGreaterEqual(img.width, 1000)
        self.assertLess(min(img.convert("L").getdata()), 250)  # watermark ink on an otherwise blank white page
        self.login(self.staff)
        b = self.client.get(reverse("library:page", args=[self.res.pk, 1]))
        self.assertNotEqual(a.content, b.content)  # a different name is printed on it

    def test_page_bounds_and_width_clamp(self):
        self.login(self.other)
        self.assertEqual(self.client.get(reverse("library:page", args=[self.res.pk, 3])).status_code, 404)
        big = self.client.get(reverse("library:page", args=[self.res.pk, 2]) + "?w=99999")
        self.assertLessEqual(Image.open(io.BytesIO(big.content)).width, 2200)

    def test_anonymous_cannot_get_pages(self):
        self.assertEqual(self.client.get(reverse("library:page", args=[self.res.pk, 1])).status_code, 302)


class HostedVideoTests(DiamondTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.topic = Topic.objects.create(subject=cls.maths_bgcse, number=1, title="Types of Numbers")
        r = Resource(subject=cls.maths_bgcse, resource_type=ResourceType.objects.get(code="video-lecture"), title="Lesson",
                     topic=cls.topic, is_published=True)
        r.video_file.save("v.mp4", ContentFile(MP4), save=False)
        r.save()
        cls.vid = r

    def test_player_has_no_download_and_watermark(self):
        self.login(self.other)
        r = self.client.get(reverse("library:detail", args=[self.vid.pk]))
        self.assertContains(r, "nodownload")
        self.assertNotContains(r, "rd-vmark")
        self.assertNotContains(r, "bgcse@example.com")  # no student name on the video
        self.assertTrue(self.vid.is_video and self.vid.is_hosted_video)

    def test_stream_supports_ranges(self):
        self.login(self.other)
        url = reverse("library:video", args=[self.vid.pk])
        full = self.client.get(url)
        self.assertEqual(full.status_code, 200)
        self.assertEqual(b"".join(full.streaming_content), MP4)
        part = self.client.get(url, HTTP_RANGE="bytes=100-199")
        self.assertEqual(part.status_code, 206)
        self.assertEqual(part["Content-Range"], f"bytes 100-199/{len(MP4)}")
        self.assertEqual(b"".join(part.streaming_content), MP4[100:200])
        self.assertEqual(self.client.get(url, HTTP_RANGE=f"bytes={len(MP4) + 5}-").status_code, 416)

    def test_video_in_locked_topic_not_streamed(self):
        t4 = Topic.objects.create(subject=self.maths_bgcse, number=4, title="Locked")
        self.vid.topic = t4
        self.vid.save()
        self.login(self.other)
        self.assertEqual(self.client.get(reverse("library:video", args=[self.vid.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("library:detail", args=[self.vid.pk])).status_code, 403)

    def test_rejects_non_mp4(self):
        from django.core.exceptions import ValidationError
        from django.core.files.uploadedfile import SimpleUploadedFile
        from apps.resources.models import validate_video
        with self.assertRaises(ValidationError):
            validate_video(SimpleUploadedFile("x.mp4", b"not a video at all, sorry"))


class ImporterTests(DiamondTestCase):
    def test_import_is_idempotent_and_restores_missing_files(self):
        src = Path(tempfile.mkdtemp(prefix="diamond-content-"))
        (src / "a.pdf").write_bytes(PDF)
        (src / "a.mp4").write_bytes(MP4)
        item = {"level": "BGCSE", "subject": "Mathematics", "topic": {"number": 1, "title": "Types of Numbers"}}
        (src / "manifest.json").write_text(json.dumps({"items": [
            {**item, "type": "notes", "title": "N", "file": "a.pdf"},
            {**item, "type": "video-lecture", "title": "V", "video_file": "a.mp4"}]}))
        with override_settings(BASE_DIR=src.parent):
            (src.parent / "content").mkdir(exist_ok=True)
            target = src.parent / "content"
            for f in src.iterdir():
                (target / f.name).write_bytes(f.read_bytes())
            call_command("import_content")
            call_command("import_content")
            self.assertEqual(Resource.objects.filter(title__in=["N", "V"]).count(), 2)
            self.assertEqual(Topic.objects.filter(subject=self.maths_bgcse, number=1).count(), 1)
            n = Resource.objects.get(title="N")
            n.file.delete(save=True)  # container restarted: private storage is empty again
            call_command("import_content")
            n.refresh_from_db()
            self.assertTrue(n.file.storage.exists(n.file.name))
            self.assertTrue(Resource.objects.get(title="V").is_hosted_video)
