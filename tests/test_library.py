from django.test import SimpleTestCase
from django.urls import reverse

from apps.dashboard.models import StudentActivity
from apps.resources.models import SavedResource
from apps.subscriptions.services import activate_subscription
from apps.subscriptions.models import StudentSubscription

from .base import DiamondTestCase


class AccessTests(DiamondTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.free = cls.make_resource(cls.maths_jce, free=True, title="Free JCE")
        cls.paid = cls.make_resource(cls.maths_jce, title="Paid JCE")
        cls.draft = cls.make_resource(cls.maths_jce, free=True, published=False, title="Draft JCE")
        cls.bg = cls.make_resource(cls.maths_bgcse, free=True, title="Free BGCSE")

    def subscribe(self, user, plan):
        sub = StudentSubscription.objects.create(user=user, plan=plan)
        activate_subscription(sub)

    def file(self, r):
        return self.client.get(reverse("library:file", args=[r.pk]))

    def test_anonymous_redirected_to_login(self):
        self.assertEqual(self.file(self.free).status_code, 302)

    def test_free_resource_open_without_subscription(self):
        self.login(self.student)
        r = self.file(self.free)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertIn("no-store", r["Cache-Control"])
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")

    def test_paid_resource_blocked_without_subscription_but_page_explains(self):
        self.login(self.student)
        self.assertEqual(self.file(self.paid).status_code, 404)
        self.assertEqual(self.client.get(reverse("library:download", args=[self.paid.pk])).status_code, 404)
        r = self.client.get(reverse("library:detail", args=[self.paid.pk]))
        self.assertEqual(r.status_code, 403)
        self.assertContains(r, "active subscription", status_code=403)

    def test_paid_resource_open_with_subscription(self):
        self.subscribe(self.student, self.jce_plan)
        self.login(self.student)
        self.assertEqual(self.file(self.paid).status_code, 200)

    def test_other_level_never_reachable_even_if_free_or_subscribed(self):
        self.subscribe(self.student, self.jce_plan)
        self.login(self.student)
        self.assertEqual(self.file(self.bg).status_code, 404)
        self.assertEqual(self.client.get(reverse("library:detail", args=[self.bg.pk])).status_code, 404)

    def test_subscription_for_other_level_does_not_unlock(self):
        sub = StudentSubscription.objects.create(user=self.student, plan=self.bgcse_plan)
        activate_subscription(sub)
        self.login(self.student)
        self.assertEqual(self.file(self.paid).status_code, 404)

    def test_unpublished_hidden_from_students_but_not_staff(self):
        self.login(self.student)
        self.assertEqual(self.file(self.draft).status_code, 404)
        self.client.logout()
        self.login(self.staff)
        self.assertEqual(self.file(self.draft).status_code, 200)

    def test_library_lists_only_own_level_published(self):
        self.login(self.student)
        r = self.client.get(reverse("library:home"))
        titles = [x.title for x in r.context["page"].object_list]
        self.assertCountEqual(titles, ["Free JCE", "Paid JCE"])

    def test_search_and_filters(self):
        self.login(self.student)
        r = self.client.get(reverse("library:home"), {"q": "paid"})
        self.assertEqual([x.title for x in r.context["page"].object_list], ["Paid JCE"])
        r = self.client.get(reverse("library:home"), {"type": "mark-scheme"})
        self.assertEqual(r.context["total"], 0)
        r = self.client.get(reverse("library:home"), {"sort": "title"})
        self.assertEqual([x.title for x in r.context["page"].object_list], ["Free JCE", "Paid JCE"])
        r = self.client.get(reverse("library:home"), {"subject": "abc", "year": "x"})  # junk is ignored, not a 500
        self.assertEqual(r.status_code, 200)

    def test_viewing_records_activity_and_recent(self):
        self.login(self.student)
        self.client.get(reverse("library:detail", args=[self.free.pk]))
        self.assertTrue(StudentActivity.objects.filter(user=self.student, action="view", resource=self.free).exists())
        self.assertEqual(self.student.recent_resources.get().view_count, 1)

    def test_save_toggle_and_cannot_save_locked(self):
        self.login(self.student)
        url = reverse("library:save", args=[self.free.pk])
        self.client.post(url)
        self.assertTrue(SavedResource.objects.filter(user=self.student, resource=self.free).exists())
        self.client.post(url)
        self.assertFalse(SavedResource.objects.filter(user=self.student, resource=self.free).exists())
        self.assertEqual(self.client.post(reverse("library:save", args=[self.paid.pk])).status_code, 404)

    def test_dashboard_progress_is_real(self):
        self.login(self.student)
        r = self.client.get(reverse("dashboard:home"))
        self.assertEqual((r.context["opened_count"], r.context["total_available"], r.context["progress"]), (0, 2, 0))
        self.client.get(reverse("library:detail", args=[self.free.pk]))
        r = self.client.get(reverse("dashboard:home"))
        self.assertEqual((r.context["opened_count"], r.context["progress"]), (1, 50))

    def test_side_by_side_requires_same_paper_and_access(self):
        from apps.academics.models import Paper
        paper = Paper.objects.create(subject=self.maths_jce, year=self.year, number=1)
        qp = self.make_resource(self.maths_jce, "question-paper", free=True, paper=paper, title="QP")
        ms = self.make_resource(self.maths_jce, "mark-scheme", free=False, paper=paper, title="MS")
        self.login(self.student)
        self.assertEqual(self.client.get(reverse("library:side_by_side", args=[qp.pk, ms.pk])).status_code, 404)
        self.subscribe(self.student, self.jce_plan)
        self.assertEqual(self.client.get(reverse("library:side_by_side", args=[qp.pk, ms.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("library:side_by_side", args=[qp.pk, self.free.pk])).status_code, 404)


class StorageTests(DiamondTestCase):
    def test_private_files_have_no_public_url(self):
        r = self.make_resource(self.maths_jce, free=True)
        with self.assertRaises(ValueError):
            r.file.url

    def test_upload_validation_rejects_non_pdf_and_deletes_file_with_record(self):
        from django.core.exceptions import ValidationError
        from django.core.files.uploadedfile import SimpleUploadedFile
        from apps.resources.models import validate_pdf
        with self.assertRaises(ValidationError):
            validate_pdf(SimpleUploadedFile("a.pdf", b"<html>not a pdf</html>"))
        r = self.make_resource(self.maths_jce)
        path = r.file.path
        import os
        self.assertTrue(os.path.exists(path))
        r.delete()
        self.assertFalse(os.path.exists(path))


class SubjectVisibilityTests(DiamondTestCase):
    def test_landing_shows_subject_strip_and_library_shows_own_level(self):
        # Subject names are public (the level pages list them); only the resources behind them are gated.
        home = self.client.get(reverse("core:home"))
        self.assertContains(home, "subject-picker--strip")
        self.login(self.student)
        lib = self.client.get(reverse("library:home"))
        self.assertContains(lib, "subject-tile")
        self.assertContains(lib, "Design and Technology")
        self.assertNotContains(lib, "Additional Mathematics")  # BGCSE-only, must not appear for a JCE student


class HomeShowsOnlyOwnLevelTests(DiamondTestCase):
    def test_signed_in_student_sees_only_their_level_on_home(self):
        self.login(self.other)  # the BGCSE student from the shared fixtures
        home = self.client.get(reverse("core:home"))
        self.assertContains(home, "What BGCSE includes.")
        self.assertNotContains(home, 'id="level-jce"')
        self.assertNotContains(home, "JCE monthly")
        self.assertContains(home, "BGCSE monthly")

    def test_visitor_sees_both_levels(self):
        home = self.client.get(reverse("core:home"))
        self.assertContains(home, 'id="level-jce"')
        self.assertContains(home, 'id="level-bgcse"')


class PublicLevelAndSubjectFlowTests(DiamondTestCase):
    def test_visitor_can_browse_a_level_without_an_account(self):
        page = self.client.get(reverse("core:level", args=["JCE"]))
        self.assertContains(page, "Mathematics")
        self.assertNotContains(page, "Additional Mathematics")

    def test_subject_gate_offers_both_log_in_and_sign_up(self):
        gate = self.client.get(reverse("core:subject", args=["JCE", "mathematics"]))
        self.assertContains(gate, reverse("accounts:login"))
        self.assertContains(gate, reverse("accounts:register"))
        self.assertContains(gate, ">Log in<")
        self.assertContains(gate, ">Sign up<")

    def test_signed_in_student_goes_straight_to_the_subject_in_their_library(self):
        self.login(self.student)  # JCE student
        r = self.client.get(reverse("core:subject", args=["JCE", "mathematics"]))
        self.assertRedirects(r, reverse("library:subject", args=[self.maths_jce.pk]), fetch_redirect_response=False)

    def test_student_of_another_level_is_sent_to_their_own_library(self):
        self.login(self.student)  # JCE student clicks a BGCSE subject
        r = self.client.get(reverse("core:subject", args=["BGCSE", "mathematics"]))
        self.assertRedirects(r, reverse("library:home"), fetch_redirect_response=False)

    def test_login_and_register_keep_the_next_page(self):
        gate = reverse("core:subject", args=["JCE", "mathematics"])
        login = self.client.get(reverse("accounts:login"), {"next": gate})
        self.assertContains(login, f'value="{gate}"')
        register = self.client.get(reverse("accounts:register"), {"level": "JCE", "next": gate})
        self.assertContains(register, f'value="{gate}"')
        self.assertContains(register, "Log in")


class SubjectPhotosAndOrderTests(DiamondTestCase):
    def test_english_maths_then_sciences_come_first(self):
        from apps.academics.subject_art import sort_subjects
        from apps.academics.models import Subject
        names = [s.name for s in sort_subjects(Subject.objects.select_related("level").filter(level=self.bgcse, is_active=True))]
        self.assertEqual(names[:2], ["Mathematics", "Additional Mathematics"])
        self.assertEqual(names[2:8], ["Science (Single Award)", "Science (Double Award)", "Biology", "Chemistry", "Physics", "Human and Social Biology"])
        self.assertEqual(names[8:10], ["English Language", "Setswana"])
        from apps.academics.subject_art import _FIRST
        rest = [n for n in names[10:] if n not in _FIRST]
        self.assertEqual(rest, sorted(rest))
        jce = [s.name for s in sort_subjects(Subject.objects.select_related("level").filter(level=self.jce, is_active=True))]
        self.assertEqual(jce[:5], ["Mathematics", "Science", "English", "Setswana", "Agriculture"])
        self.assertEqual(jce[5:7], ["Social Studies", "Moral Education"])
        self.assertNotIn("General Science", jce)

    def test_every_seeded_subject_has_a_photo_that_exists(self):
        from pathlib import Path
        from django.conf import settings
        from apps.academics.models import Subject
        from apps.academics.subject_art import photo_for
        root = Path(settings.BASE_DIR) / "static" / "img" / "subjects"
        for s in Subject.objects.filter(level__in=[self.jce, self.bgcse]):
            key = photo_for(s.name, s.level.code)
            self.assertTrue(key, f"no photo mapped for {s}")
            self.assertTrue((root / f"{key}.jpg").exists(), f"missing file for {s}")

    def test_level_page_shows_photos(self):
        page = self.client.get(reverse("core:level", args=["JCE"]))
        self.assertContains(page, "img/subjects/english")


class SetswanaPhotoPerLevelTests(SimpleTestCase):
    def test_bgce_setswana_uses_its_own_photo(self):
        from apps.academics.subject_art import photo_for
        self.assertEqual(photo_for("Setswana", "JCE"), "setswana")
        self.assertEqual(photo_for("Setswana", "BGCSE"), "setswana-basket-2")


class HomePageSectionsTests(DiamondTestCase):
    def test_visitor_sees_level_buttons_strip_and_level_photos(self):
        page = self.client.get(reverse("core:home"))
        self.assertContains(page, "hero-picks")
        self.assertContains(page, "data-slides")
        self.assertContains(page, "subject-picker--strip")
        self.assertContains(page, "step-icon")

    def test_strip_mixes_both_levels_without_repeating_a_photo(self):
        from apps.academics.subject_art import photo_for, strip_subjects
        from apps.academics.models import ExamLevel
        subjects = strip_subjects(list(ExamLevel.objects.filter(is_active=True)))
        self.assertTrue({"JCE", "BGCSE"} <= {s.level.code for s in subjects})
        keys = [photo_for(s.name, s.level.code) for s in subjects]
        self.assertEqual(len(keys), len(set(keys)))

    def test_level_photo_files_exist_for_every_mapped_level(self):
        from pathlib import Path
        from django.conf import settings
        from apps.academics.subject_art import LEVEL_PHOTO
        for key in LEVEL_PHOTO.values():
            self.assertTrue((Path(settings.BASE_DIR) / "static" / "img" / "levels" / f"{key}.jpg").exists())

    def test_feature_boxes_are_links(self):
        page = self.client.get(reverse("core:home"))
        self.assertContains(page, '<a class="feature" href="#levels">', count=4)
        self.assertContains(page, "feature__go")

    def test_strip_puts_maths_and_sciences_first_then_business_stats_accounting(self):
        from apps.academics.subject_art import strip_subjects
        from apps.academics.models import ExamLevel
        names = [s.name for s in strip_subjects(list(ExamLevel.objects.filter(is_active=True)))]
        self.assertEqual(names[:2], ["Mathematics", "Mathematics"])
        sciences = {"Science", "Science (Double Award)", "Biology", "Chemistry", "Physics", "Human and Social Biology", "Additional Mathematics"}
        self.assertTrue(sciences <= set(names[:10]))
        self.assertLess(names.index("Biology"), names.index("Business Studies"))
        self.assertLess(names.index("Business Studies"), names.index("Statistics"))
        self.assertLess(names.index("Statistics"), names.index("Accounting"))
        self.assertLess(names.index("Accounting"), names.index("English Language"))



class SubjectFolderTests(DiamondTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.free = cls.make_resource(cls.maths_jce, free=True, title="Free JCE")
        cls.draft = cls.make_resource(cls.maths_jce, free=True, published=False, title="Draft JCE")

    def test_hub_shows_every_folder_and_counts(self):
        self.login(self.student)
        r = self.client.get(reverse("library:subject", args=[self.maths_jce.pk]))
        self.assertEqual(r.status_code, 200)
        for name in ("Past papers", "Notes", "Video lectures", "Topic questions", "Syllabus"):
            self.assertContains(r, name)
        self.assertContains(r, "Coming soon")

    def test_folder_lists_only_published_items_of_its_types(self):
        self.login(self.student)
        folder = {f["slug"]: f for f in __import__("apps.resources.folders", fromlist=["FOLDERS"]).FOLDERS}
        slug = next(s for s, f in folder.items() if self.free.resource_type.code in f["types"])
        r = self.client.get(reverse("library:folder", args=[self.maths_jce.pk, slug]))
        self.assertContains(r, "Free JCE")
        self.assertNotContains(r, "Draft JCE")

    def test_unknown_folder_is_404(self):
        self.login(self.student)
        self.assertEqual(self.client.get(reverse("library:folder", args=[self.maths_jce.pk, "nope"])).status_code, 404)

    def test_other_levels_subject_and_anonymous_are_blocked(self):
        url = reverse("library:subject", args=[self.maths_bgcse.pk])
        self.assertEqual(self.client.get(url).status_code, 302)  # anonymous -> login
        self.login(self.student)  # JCE student
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_video_link_becomes_a_privacy_friendly_embed(self):
        from apps.resources.models import Resource
        r = Resource(video_url="https://youtu.be/dQw4w9WgXcQ")
        self.assertEqual(r.embed_url, "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?rel=0")
        self.assertEqual(Resource(video_url="https://vimeo.com/123456").embed_url, "https://player.vimeo.com/video/123456")
        self.assertEqual(Resource(video_url="https://example.com/x").embed_url, "")
