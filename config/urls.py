from django.conf import settings
from django.contrib import admin
from django.http import HttpResponse
from django.urls import include, path

def stub(request, *a, **k):
    return HttpResponse("stub")

def ns(name, *names):
    return include(([path(f"{n}/", stub, name=n) for n in names], name))

urlpatterns = [
    path("", include("apps.core.urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("library/", include("apps.resources.urls")),
    path("subscription/", include("apps.subscriptions.urls")),
    path("payments/", include("apps.payments.urls")),
    path("dashboard/", include("apps.dashboard.urls")),
    path(settings.ADMIN_URL, admin.site.urls),
    path("manage/", include("apps.dashboard.manage_urls")),
]
