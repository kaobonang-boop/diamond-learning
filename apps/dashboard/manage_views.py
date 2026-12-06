"""Staff area. Every view requires is_staff; every change is written to the audit log."""
from datetime import timedelta
from functools import wraps

from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.academics.models import AcademicYear, ExamLevel, ExaminationPeriod, Paper, ProgressionRule, Subject
from apps.accounts.models import StudentProfile, User
from apps.payments.models import PaymentTransaction
from apps.resources.models import Resource, ResourceType, Topic
from apps.subscriptions.models import StudentSubscription, SubscriptionPlan

from .audit import log
from .models import AuditLog, StudentActivity


def staff_required(view):
    @wraps(view)
    def wrapper(request, *a, **kw):
        if not request.user.is_authenticated:
            from django.contrib.auth.views import redirect_to_login
            return redirect_to_login(request.get_full_path())
        if not (request.user.is_staff and request.user.is_active):
            raise PermissionDenied
        return view(request, *a, **kw)
    return wrapper


# ---- analytics (real records only) ------------------------------------------
@staff_required
def home(request):
    today = timezone.localdate()
    week = timezone.now() - timedelta(days=7)
    students = StudentProfile.objects.all()
    active_subs = StudentSubscription.objects.filter(status="active", starts_on__lte=today, ends_on__gte=today)
    paid = PaymentTransaction.objects.filter(status="succeeded")
    ctx = {
        "total_students": students.count(),
        "by_level": ExamLevel.objects.annotate(n=Count("students")).order_by("order"),
        "new_week": User.objects.filter(date_joined__gte=week, profile__isnull=False).count(),
        "active_subs": active_subs.count(),
        "active_by_level": ExamLevel.objects.annotate(n=Count("plans__subscriptions", filter=Q(plans__subscriptions__in=active_subs))).order_by("order"),
        "revenue": paid.aggregate(t=Sum("amount"))["t"] or 0,
        "revenue_month": paid.filter(verified_at__gte=timezone.now() - timedelta(days=30)).aggregate(t=Sum("amount"))["t"] or 0,
        "failed_week": PaymentTransaction.objects.filter(status="failed", created_at__gte=week).count(),
        "resources_total": Resource.objects.count(),
        "resources_published": Resource.objects.filter(is_published=True).count(),
        "views_week": StudentActivity.objects.filter(action="view", created_at__gte=week).count(),
        "downloads_week": StudentActivity.objects.filter(action="download", created_at__gte=week).count(),
        "popular": Resource.objects.annotate(n=Count("activities", filter=Q(activities__action="view"))).filter(n__gt=0).order_by("-n")[:8],
        "recent_payments": PaymentTransaction.objects.select_related("user", "subscription__plan")[:8],
    }
    return render(request, "manage/home.html", ctx)


# ---- students ---------------------------------------------------------------
@staff_required
def students(request):
    q = request.GET.get("q", "").strip()
    qs = User.objects.filter(profile__isnull=False).select_related("profile__level")
    if q:
        qs = qs.filter(Q(email__icontains=q) | Q(full_name__icontains=q) | Q(profile__school_name__icontains=q))
    if request.GET.get("level"):
        qs = qs.filter(profile__level__code=request.GET["level"])
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    return render(request, "manage/students.html", {"page": page, "q": q, "levels": ExamLevel.objects.all(), "level": request.GET.get("level", "")})


class StudentForm(forms.Form):
    level = forms.ModelChoiceField(ExamLevel.objects.all())
    is_active = forms.BooleanField(required=False, label="Account active (untick to suspend)")


@staff_required
def student_detail(request, pk):
    user = get_object_or_404(User.objects.select_related("profile__level"), pk=pk, profile__isnull=False)
    form = StudentForm(request.POST or None, initial={"level": user.profile.level, "is_active": user.is_active})
    if request.method == "POST" and form.is_valid():
        old = (user.profile.level.code, user.is_active)
        user.profile.level = form.cleaned_data["level"]
        user.profile.save()
        user.is_active = form.cleaned_data["is_active"]
        user.save(update_fields=["is_active"])
        log(request, "student.update", user, level=f"{old[0]}->{user.profile.level.code}", active=f"{old[1]}->{user.is_active}")
        messages.success(request, "Student updated.")
        return redirect("manage:student", pk=pk)
    return render(request, "manage/student.html", {
        "student": user, "form": form,
        "subs": user.subscriptions.select_related("plan__level")[:10], "payments": user.payments.select_related("subscription__plan")[:10],
        "activity": user.activities.select_related("resource")[:10],
    })


# ---- resources ---------------------------------------------------------------
class ResourceForm(forms.ModelForm):
    class Meta:
        model = Resource
        fields = ["subject", "topic", "paper", "resource_type", "title", "description", "file", "video_file", "video_url", "is_published", "is_free"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3}), "file": forms.FileInput(attrs={"accept": "application/pdf"}), "video_file": forms.FileInput(attrs={"accept": "video/mp4"})}  # plain input: the clearable widget would ask for a public URL

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        if not self.instance._state.adding:
            self.fields["file"].required = False
            if self.instance.file:
                self.fields["file"].help_text = f"Current file: {self.instance.file.name.rsplit('/', 1)[-1]}. Leave empty to keep it."
        self.fields["file"].required = False
        self.fields["paper"].required = False
        self.fields["topic"].required = False
        self.fields["video_file"].required = False
        self.fields["topic"].label_from_instance = lambda t: f"{t.subject.level.code} {t.subject.name} · Topic {t.number}: {t.title}"
        self.fields["topic"].queryset = Topic.objects.select_related("subject__level")
        self.fields["subject"].label_from_instance = lambda s: f"{s.level.code}: {s.name}"
        self.fields["paper"].label_from_instance = lambda p: f"{p.subject.level.code} {p.subject.name} {p.year} Paper {p.number}"
        self.fields["paper"].queryset = Paper.objects.select_related("subject__level", "year")

    def clean(self):
        data = super().clean()
        rtype, paper = data.get("resource_type"), data.get("paper")
        if rtype and rtype.is_paper_related and not paper:
            self.add_error("paper", f"{rtype.name} must be linked to a paper.")
        has_file = bool(data.get("file")) or bool(self.instance and self.instance.file)
        has_video = bool(data.get("video_url")) or bool(data.get("video_file")) or bool(self.instance and self.instance.video_file)
        topic = data.get("topic")
        if topic and data.get("subject") and topic.subject_id != data["subject"].pk:
            self.add_error("topic", "This topic belongs to a different subject.")
        if rtype and rtype.code == "video-lecture" and not has_video:
            self.add_error("video_url", "A video lecture needs an MP4 upload or a YouTube/Vimeo link.")
        elif rtype and rtype.code != "video-lecture" and not has_file:
            self.add_error("file", "Upload the PDF for this resource.")
        if data.get("video_url") and "video" in (rtype.code if rtype else "") and not Resource(video_url=data["video_url"]).embed_url:
            self.add_error("video_url", "Use a YouTube or Vimeo share link.")
        if paper and data.get("subject") and paper.subject_id != data["subject"].pk:
            self.add_error("paper", "This paper belongs to a different subject.")
        return data


@staff_required
def resources(request):
    q = request.GET.get("q", "").strip()
    qs = Resource.objects.select_related("subject__level", "resource_type", "year").order_by("-created_at")
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(subject__name__icontains=q))
    if request.GET.get("status") == "draft":
        qs = qs.filter(is_published=False)
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    return render(request, "manage/resources.html", {"page": page, "q": q})


@staff_required
def resource_edit(request, pk=None):
    instance = get_object_or_404(Resource, pk=pk) if pk else None
    form = ResourceForm(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        if not obj.uploaded_by_id:
            obj.uploaded_by = request.user
        obj.save()
        log(request, "resource.update" if instance else "resource.create", obj, title=obj.title, published=obj.is_published)
        messages.success(request, "Resource saved.")
        return redirect("manage:resources")
    return render(request, "manage/resource_form.html", {"form": form, "instance": instance})


@staff_required
@require_POST
def resource_delete(request, pk):
    obj = get_object_or_404(Resource, pk=pk)
    title = obj.title
    obj.delete()
    log(request, "resource.delete", None, title=title, id=pk)
    messages.success(request, f"Deleted “{title}”.")
    return redirect("manage:resources")


# ---- generic CRUD for small reference tables --------------------------------
class Crud:
    def __init__(self, key, model, fields, title, columns):
        self.key, self.model, self.fields, self.title, self.columns = key, model, fields, title, columns
        self.form_class = forms.modelform_factory(model, fields=fields)

    def list(self, request):
        return render(request, "manage/crud_list.html", {"c": self, "rows": [(o, [str(getattr(o, c)) if not callable(getattr(o, c)) else str(getattr(o, c)()) for c in self.columns]) for o in self.model.objects.all()[:200]]})

    def edit(self, request, pk=None):
        instance = get_object_or_404(self.model, pk=pk) if pk else None
        form = self.form_class(request.POST or None, instance=instance)
        if request.method == "POST" and form.is_valid():
            obj = form.save()
            log(request, f"{self.key}.{'update' if instance else 'create'}", obj, name=str(obj))
            messages.success(request, "Saved.")
            return redirect(f"manage:{self.key}")
        return render(request, "manage/crud_form.html", {"c": self, "form": form, "instance": instance})

    def delete(self, request, pk):
        obj = get_object_or_404(self.model, pk=pk)
        name = str(obj)
        try:
            obj.delete()
            log(request, f"{self.key}.delete", None, name=name)
            messages.success(request, f"Deleted {name}.")
        except ProtectedError:
            messages.error(request, f"{name} is in use and cannot be deleted. Deactivate it instead if it has an active flag.")
        return redirect(f"manage:{self.key}")


CRUDS = [
    Crud("plans", SubscriptionPlan, ["level", "name", "description", "price", "months", "is_active"], "Plans", ["level", "name", "price", "months", "is_active"]),
    Crud("subjects", Subject, ["level", "name", "slug", "is_active"], "Subjects", ["level", "name", "is_active"]),
    Crud("years", AcademicYear, ["year"], "Academic years", ["year"]),
    Crud("topics", Topic, ["subject", "number", "title"], "Topics", ["subject", "number", "title"]),
    Crud("papers", Paper, ["subject", "year", "number", "title"], "Papers", ["subject", "year", "number"]),
    Crud("periods", ExaminationPeriod, ["level", "academic_year", "name", "starts_on", "ends_on"], "Examination periods", ["level", "academic_year", "starts_on", "ends_on"]),
    Crud("rules", ProgressionRule, ["from_level", "to_level", "prompt_text", "is_active"], "Level upgrades", ["from_level", "to_level", "is_active"]),
]


# ---- payments & audit ---------------------------------------------------------
@staff_required
def payments(request):
    qs = PaymentTransaction.objects.select_related("user", "subscription__plan__level")
    if request.GET.get("status"):
        qs = qs.filter(status=request.GET["status"])
    page = Paginator(qs, 30).get_page(request.GET.get("page"))
    return render(request, "manage/payments.html", {"page": page, "status": request.GET.get("status", ""), "statuses": PaymentTransaction.Status.choices})


@staff_required
def audit(request):
    page = Paginator(AuditLog.objects.all(), 40).get_page(request.GET.get("page"))
    return render(request, "manage/audit.html", {"page": page})
