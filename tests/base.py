import shutil
import tempfile
from datetime import date, timedelta

from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.academics.models import AcademicYear, ExamLevel, ExaminationPeriod, Paper, Subject
from apps.accounts.models import StudentProfile, User
from apps.resources.models import Resource, ResourceType
from apps.subscriptions.models import SubscriptionPlan

def _make_pdf(pages=2):
    import io
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument.new()
    for _ in range(pages):
        doc.new_page(400, 560)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


PDF = _make_pdf()
PW = "a-long-test-password-1"
TMP = tempfile.mkdtemp(prefix="diamond-tests-")


@override_settings(PRIVATE_MEDIA_ROOT=TMP, RATELIMIT_ENABLE=False, PAYMENT_SANDBOX_ENABLED=True, PAYMENT_WEBHOOK_SECRET="test-secret",
                   EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class DiamondTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)

    @classmethod
    def setUpTestData(cls):
        # Levels, resource types and the JCE->BGCSE rule come from data migrations.
        cls.jce, cls.bgcse = ExamLevel.objects.get(code="JCE"), ExamLevel.objects.get(code="BGCSE")
        cls.today = timezone.localdate()
        cls.year, _ = AcademicYear.objects.get_or_create(year=2024)
        cls.this_year, _ = AcademicYear.objects.get_or_create(year=cls.today.year)
        cls.period_end = cls.today + timedelta(days=45)
        for lvl in (cls.jce, cls.bgcse):
            ExaminationPeriod.objects.create(level=lvl, academic_year=cls.this_year, starts_on=cls.today, ends_on=cls.period_end)
        cls.maths_jce, _ = Subject.objects.get_or_create(level=cls.jce, name="Mathematics", defaults={"slug": "mathematics"})
        cls.maths_bgcse, _ = Subject.objects.get_or_create(level=cls.bgcse, name="Mathematics", defaults={"slug": "mathematics"})
        cls.jce_plan = SubscriptionPlan.objects.create(level=cls.jce, name="JCE monthly", price=50, months=1)
        cls.bgcse_plan = SubscriptionPlan.objects.create(level=cls.bgcse, name="BGCSE monthly", price=70, months=1)
        cls.student = cls.make_student("jce@example.com", cls.jce)
        cls.other = cls.make_student("bgcse@example.com", cls.bgcse)
        cls.staff = User.objects.create_user(email="staff@example.com", password=PW, full_name="Staff", is_staff=True)

    @staticmethod
    def make_student(email, level):
        u = User.objects.create_user(email=email, password=PW, full_name="Test Student")
        StudentProfile.objects.create(user=u, level=level)
        return u

    @classmethod
    def make_resource(cls, subject, rtype="question-paper", free=False, published=True, title=None, paper=None):
        r = Resource(subject=subject, resource_type=ResourceType.objects.get(code=rtype), title=title or f"{subject} {rtype}",
                     is_free=free, is_published=published, paper=paper, year=cls.year)
        r.file.save("x.pdf", ContentFile(PDF), save=False)
        r.save()
        return r

    def login(self, user):
        self.client.force_login(user)
