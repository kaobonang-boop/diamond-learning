from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render

from apps.academics.visibility import levels_for
from apps.subscriptions.models import SubscriptionPlan


def home(request):
    levels = list(levels_for(request.user))
    plans = SubscriptionPlan.objects.filter(is_active=True, level__in=levels).select_related("level")
    return render(request, "core/home.html", {"levels": levels, "plans": plans})


def health(request):
    """Used by the host's health check. Confirms the app can reach the database."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})
