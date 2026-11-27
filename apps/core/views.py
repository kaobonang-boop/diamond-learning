from django.db import connection
from django.db.models import Prefetch
from django.http import JsonResponse
from django.shortcuts import render

from apps.academics.models import ExamLevel, Subject
from apps.subscriptions.models import SubscriptionPlan


def home(request):
    levels = list(
        ExamLevel.objects.filter(is_active=True).prefetch_related(
            Prefetch("subjects", queryset=Subject.objects.filter(is_active=True), to_attr="active_subjects")
        )
    )
    plans = SubscriptionPlan.objects.filter(is_active=True, level__is_active=True).select_related("level")
    return render(request, "core/home.html", {"levels": levels, "plans": plans})


def health(request):
    """Used by the host's health check. Confirms the app can reach the database."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})
