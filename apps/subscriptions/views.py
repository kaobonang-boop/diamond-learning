from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from apps.payments.models import PaymentTransaction
from apps.payments.services import plans_open_to
from apps.subscriptions.services import compute_access_end, get_current_subscription
from django.utils import timezone


@login_required
def overview(request):
    if not request.user.is_student:
        return redirect("core:home")
    today = timezone.localdate()
    plans, offer = plans_open_to(request.user)
    rows = []
    for p in plans:
        ends, capped = compute_access_end(p.level, p.months, today, today)
        rows.append({"plan": p, "ends_on": ends, "capped": capped, "is_upgrade": p.level_id != request.user.profile.level_id})
    ctx = {
        "current": get_current_subscription(request.user), "rows": rows, "offer": offer,
        "payments": PaymentTransaction.objects.filter(user=request.user).select_related("subscription__plan__level")[:20],
    }
    return render(request, "subscriptions/overview.html", ctx)
