"""Creates clearly-labelled DEMO data so the platform can be tried end to end.

Nothing here is an official paper or real content. Every title starts with "DEMO".
Never run this against production unless you intend to.
"""
import io
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.utils.text import slugify
from PIL import Image, ImageDraw

from apps.academics.models import AcademicYear, ExamLevel, ExaminationPeriod, Paper, Subject
from apps.accounts.models import StudentProfile
from apps.resources.models import Resource, ResourceType
from apps.subscriptions.models import SubscriptionPlan

User = get_user_model()
DEMO_PASSWORD = "demo-password-123"


def demo_pdf(title, lines, pages=2):
    imgs = []
    for n in range(1, pages + 1):
        im = Image.new("RGB", (794, 1123), "white")
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, 794, 12], fill=(8, 123, 197))
        d.text((60, 70), "DEMO DOCUMENT: NOT AN OFFICIAL PAPER", fill=(180, 40, 40))
        d.text((60, 120), title, fill=(7, 21, 45))
        for i, line in enumerate(lines):
            d.text((60, 180 + i * 30), line, fill=(60, 70, 85))
        d.text((60, 1060), f"Page {n} of {pages}", fill=(100, 110, 125))
        imgs.append(im)
    buf = io.BytesIO()
    imgs[0].save(buf, format="PDF", save_all=True, append_images=imgs[1:])
    return buf.getvalue()


class Command(BaseCommand):
    help = "Create DEMO subjects, periods, plans, resources and sample student accounts."

    def handle(self, *args, **opts):
        today = timezone.localdate()
        year, _ = AcademicYear.objects.get_or_create(year=today.year - 1)
        this_year, _ = AcademicYear.objects.get_or_create(year=today.year)
        for lvl in ExamLevel.objects.all():
            ExaminationPeriod.objects.get_or_create(
                level=lvl, academic_year=this_year,
                defaults={"name": f"DEMO {lvl.code} {this_year}", "starts_on": today + timedelta(days=60), "ends_on": date(today.year + 1, 1, 31) if today.month > 6 else date(today.year, 12, 15)},
            )
            SubscriptionPlan.objects.get_or_create(level=lvl, name=f"DEMO {lvl.code} monthly", defaults={"price": 50, "months": 1, "description": "Demo plan, not a real price."})
        qp, ms = ResourceType.objects.get(code="question-paper"), ResourceType.objects.get(code="mark-scheme")
        notes = ResourceType.objects.get(code="revision-notes")
        count = 0
        for lvl in ExamLevel.objects.all():
            for name in ("Mathematics", "English"):
                subj, _ = Subject.objects.get_or_create(level=lvl, name=name, defaults={"slug": slugify(name)})
                paper, _ = Paper.objects.get_or_create(subject=subj, year=year, number=1)
                for rtype, free in ((qp, True), (ms, False)):
                    title = f"DEMO {lvl.code} {name} {year} Paper 1 {rtype.name}"
                    if Resource.objects.filter(title=title).exists():
                        continue
                    r = Resource(subject=subj, paper=paper, resource_type=rtype, title=title, is_published=True, is_free=free,
                                 description="Generated demo document.")
                    r.file.save("demo.pdf", ContentFile(demo_pdf(title, ["Sample content only.", "Replace with real material in the admin."])), save=False)
                    r.save()
                    count += 1
                title = f"DEMO {lvl.code} {name} revision notes"
                if not Resource.objects.filter(title=title).exists():
                    r = Resource(subject=subj, resource_type=notes, title=title, is_published=True, year=this_year)
                    r.file.save("demo.pdf", ContentFile(demo_pdf(title, ["Sample notes."], 3)), save=False)
                    r.save()
                    count += 1
        for email, name, code in (("demo.jce@example.com", "Demo JCE Student", "JCE"), ("demo.bgcse@example.com", "Demo BGCSE Student", "BGCSE")):
            if not User.objects.filter(email=email).exists():
                u = User.objects.create_user(email=email, password=DEMO_PASSWORD, full_name=name)
                StudentProfile.objects.create(user=u, level=ExamLevel.objects.get(code=code), school_name="Demo School")
        self.stdout.write(self.style.SUCCESS(f"Demo data ready ({count} resources created). Demo students use password: {DEMO_PASSWORD}"))
