from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from apps.resources.models import RecentlyViewedResource, Resource, SavedResource
from apps.subscriptions.services import current_exam_period, get_current_subscription, upgrade_offer

from .models import StudentActivity


@login_required
def home(request):
    user = request.user
    if not user.is_student:
        return redirect("manage:home") if user.is_staff else redirect("core:home")
    level = user.profile.level
    available = Resource.objects.filter(is_published=True, subject__level=level)
    opened_ids = set(StudentActivity.objects.filter(user=user, action=StudentActivity.Action.VIEW, resource__isnull=False).values_list("resource_id", flat=True))
    available_ids = set(available.values_list("pk", flat=True))
    opened = len(opened_ids & available_ids)
    total = len(available_ids)
    ctx = {
        "level": level,
        "subscription": get_current_subscription(user),
        "exam_period": current_exam_period(level),
        "upgrade": upgrade_offer(user),
        "saved": SavedResource.objects.filter(user=user, resource__is_published=True, resource__subject__level=level).select_related("resource__subject", "resource__resource_type")[:6],
        "recent": RecentlyViewedResource.objects.filter(user=user, resource__is_published=True, resource__subject__level=level).select_related("resource__subject", "resource__resource_type")[:6],
        "activity": StudentActivity.objects.filter(user=user).select_related("resource")[:8],
        "total_available": total,
        "opened_count": opened,
        "progress": round(opened * 100 / total) if total else 0,
    }
    return render(request, "dashboard/home.html", ctx)
