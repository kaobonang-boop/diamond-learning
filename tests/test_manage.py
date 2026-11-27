from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.dashboard.models import AuditLog
from apps.resources.models import Resource, ResourceType

from .base import PDF, DiamondTestCase


class ManagePermissionTests(DiamondTestCase):
    NAMES = ["home", "students", "resources", "resource_new", "payments", "audit", "plans", "subjects", "years", "papers", "periods", "rules",
             "plans_new", "subjects_new", "periods_new"]

    def test_students_and_anonymous_are_locked_out_of_every_page(self):
        for name in self.NAMES:
            url = reverse(f"manage:{name}")
            self.assertEqual(self.client.get(url).status_code, 302, name)  # to login
        self.login(self.student)
        for name in self.NAMES:
            self.assertEqual(self.client.get(reverse(f"manage:{name}")).status_code, 403, name)

    def test_student_cannot_post_changes(self):
        self.login(self.student)
        r = self.make_resource(self.maths_jce)
        self.assertEqual(self.client.post(reverse("manage:resource_delete", args=[r.pk])).status_code, 403)
        self.assertTrue(Resource.objects.filter(pk=r.pk).exists())
        self.assertEqual(self.client.post(reverse("manage:student", args=[self.other.pk]), {"level": self.jce.pk, "is_active": "on"}).status_code, 403)
        self.other.profile.refresh_from_db()
        self.assertEqual(self.other.profile.level, self.bgcse)

    def test_every_page_renders_for_staff(self):
        self.login(self.staff)
        r = self.make_resource(self.maths_jce)
        urls = [reverse(f"manage:{n}") for n in self.NAMES] + [reverse("manage:student", args=[self.student.pk]), reverse("manage:resource_edit", args=[r.pk]),
                reverse("manage:plans_edit", args=[self.jce_plan.pk])]
        for u in urls:
            self.assertEqual(self.client.get(u).status_code, 200, u)

    def test_django_admin_requires_staff(self):
        self.login(self.student)
        self.assertEqual(self.client.get("/django-admin/").status_code, 302)


class ManageActionTests(DiamondTestCase):
    def setUp(self):
        self.login(self.staff)

    def test_upload_valid_pdf_and_audit(self):
        r = self.client.post(reverse("manage:resource_new"), {
            "subject": self.maths_jce.pk, "resource_type": ResourceType.objects.get(code="syllabus").pk, "title": "Syllabus",
            "is_published": "on", "file": SimpleUploadedFile("s.pdf", PDF, content_type="application/pdf")})
        self.assertRedirects(r, reverse("manage:resources"))
        res = Resource.objects.get(title="Syllabus")
        self.assertTrue(res.is_published)
        self.assertEqual(res.uploaded_by, self.staff)
        self.assertGreater(res.file_size, 0)
        self.assertTrue(AuditLog.objects.filter(action="resource.create", actor=self.staff).exists())

    def test_new_resource_requires_a_file(self):
        r = self.client.post(reverse("manage:resource_new"), {"subject": self.maths_jce.pk, "resource_type": ResourceType.objects.get(code="syllabus").pk, "title": "NoFile"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Resource.objects.filter(title="NoFile").exists())

    def test_upload_rejects_non_pdf(self):
        r = self.client.post(reverse("manage:resource_new"), {
            "subject": self.maths_jce.pk, "resource_type": ResourceType.objects.get(code="syllabus").pk, "title": "Bad",
            "file": SimpleUploadedFile("s.pdf", b"<script>alert(1)</script>", content_type="application/pdf")})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Only PDF files")
        self.assertFalse(Resource.objects.filter(title="Bad").exists())

    def test_paper_related_type_requires_paper(self):
        r = self.client.post(reverse("manage:resource_new"), {
            "subject": self.maths_jce.pk, "resource_type": ResourceType.objects.get(code="question-paper").pk, "title": "QP",
            "file": SimpleUploadedFile("s.pdf", PDF)})
        self.assertContains(r, "must be linked to a paper")

    def test_edit_without_new_file_keeps_file(self):
        res = self.make_resource(self.maths_jce, "revision-notes", title="Old")
        r = self.client.post(reverse("manage:resource_edit", args=[res.pk]), {
            "subject": self.maths_jce.pk, "resource_type": res.resource_type.pk, "paper": "", "title": "New", "is_published": "on"})
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["form"].errors)
        res.refresh_from_db()
        self.assertEqual(res.title, "New")
        self.assertTrue(res.file.name)

    def test_delete_resource_logged(self):
        res = self.make_resource(self.maths_jce)
        self.client.post(reverse("manage:resource_delete", args=[res.pk]))
        self.assertFalse(Resource.objects.filter(pk=res.pk).exists())
        self.assertTrue(AuditLog.objects.filter(action="resource.delete").exists())

    def test_suspend_student_blocks_login_and_changes_level(self):
        self.client.post(reverse("manage:student", args=[self.student.pk]), {"level": self.bgcse.pk})
        self.student.refresh_from_db()
        self.student.profile.refresh_from_db()
        self.assertFalse(self.student.is_active)
        self.assertEqual(self.student.profile.level, self.bgcse)
        self.assertTrue(AuditLog.objects.filter(action="student.update").exists())

    def test_plan_create_and_protected_delete(self):
        self.client.post(reverse("manage:plans_new"), {"level": self.jce.pk, "name": "Term", "price": "120", "months": 3, "is_active": "on"})
        self.assertTrue(self.jce.plans.filter(name="Term").exists())
        from apps.subscriptions.models import StudentSubscription
        StudentSubscription.objects.create(user=self.student, plan=self.jce_plan)
        r = self.client.post(reverse("manage:plans_delete", args=[self.jce_plan.pk]), follow=True)
        self.assertTrue(self.jce.plans.filter(pk=self.jce_plan.pk).exists())
        self.assertContains(r, "in use")

    def test_analytics_are_real(self):
        res = self.make_resource(self.maths_jce, free=True)
        self.client.logout()
        self.login(self.student)
        self.client.get(reverse("library:detail", args=[res.pk]))
        self.client.logout()
        self.login(self.staff)
        r = self.client.get(reverse("manage:home"))
        self.assertEqual(r.context["total_students"], 2)
        self.assertEqual(r.context["views_week"], 1)
        self.assertEqual(r.context["revenue"], 0)
        self.assertEqual(r.context["popular"][0].n, 1)
