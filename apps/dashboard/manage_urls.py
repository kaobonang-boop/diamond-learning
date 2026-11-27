from django.urls import path
from django.views.decorators.http import require_POST

from . import manage_views as v

app_name = "manage"
urlpatterns = [
    path("", v.home, name="home"),
    path("students/", v.students, name="students"),
    path("students/<int:pk>/", v.student_detail, name="student"),
    path("resources/", v.resources, name="resources"),
    path("resources/new/", v.resource_edit, name="resource_new"),
    path("resources/<uuid:pk>/", v.resource_edit, name="resource_edit"),
    path("resources/<uuid:pk>/delete/", v.resource_delete, name="resource_delete"),
    path("payments/", v.payments, name="payments"),
    path("audit/", v.audit, name="audit"),
]
for c in v.CRUDS:
    urlpatterns += [
        path(f"{c.key}/", v.staff_required(c.list), name=c.key),
        path(f"{c.key}/new/", v.staff_required(c.edit), name=f"{c.key}_new"),
        path(f"{c.key}/<int:pk>/", v.staff_required(c.edit), name=f"{c.key}_edit"),
        path(f"{c.key}/<int:pk>/delete/", v.staff_required(require_POST(c.delete)), name=f"{c.key}_delete"),
    ]
