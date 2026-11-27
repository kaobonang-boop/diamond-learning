from django.urls import path

from . import views

app_name = "library"
urlpatterns = [
    path("", views.library, name="home"),
    path("<uuid:pk>/", views.detail, name="detail"),
    path("<uuid:pk>/file/", views.file, name="file"),
    path("<uuid:pk>/download/", views.download, name="download"),
    path("<uuid:pk>/save/", views.toggle_save, name="save"),
    path("<uuid:pk>/with/<uuid:other_pk>/", views.side_by_side, name="side_by_side"),
]
