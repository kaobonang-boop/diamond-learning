from django.db import connection
from django.http import JsonResponse
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from apps.academics.models import ExamLevel, Subject
from apps.academics.subject_art import sort_subjects, strip_subjects
from apps.academics.visibility import levels_for
from apps.subscriptions.models import SubscriptionPlan


def home(request):
    levels = list(levels_for(request.user))
    plans = SubscriptionPlan.objects.filter(is_active=True, level__in=levels).select_related("level")
    return render(request, "core/home.html", {"levels": levels, "plans": plans, "strip": strip_subjects(levels)})


def health(request):
    """Used by the host's health check. Confirms the app can reach the database."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})


def _own_level(user):
    profile = getattr(user, "profile", None) if user.is_authenticated else None
    return profile.level if profile else None


def level_page(request, code):
    """Public list of a level's subjects. Opening a subject is what asks the visitor to sign in."""
    level = get_object_or_404(ExamLevel, code__iexact=code, is_active=True)
    own = _own_level(request.user)
    if own is not None:
        if own.pk != level.pk:
            messages.info(request, f"Your account is set to {own.code}, so that is the library you see.")
        return redirect("library:home")
    subjects = sort_subjects(Subject.objects.select_related("level").filter(level=level, is_active=True))
    return render(request, "core/level.html", {"level": level, "subjects": subjects})


def subject_page(request, code, slug):
    """Gate for one subject: signed-in students go straight to the library, visitors choose Log in or Sign up."""
    level = get_object_or_404(ExamLevel, code__iexact=code, is_active=True)
    subject = get_object_or_404(Subject, level=level, slug=slug, is_active=True)
    user = request.user
    if user.is_authenticated:
        own = _own_level(user)
        if own is None or own.pk == level.pk:
            return redirect(f"{reverse('library:home')}?subject={subject.pk}")
        messages.info(request, f"Your account is set to {own.code}, so that is the library you see.")
        return redirect("library:home")
    here = reverse("core:subject", args=[level.code, subject.slug])
    return render(request, "core/subject_gate.html", {"level": level, "subject": subject, "next": here})
