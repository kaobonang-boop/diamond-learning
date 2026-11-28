from django.urls import path

from . import views

app_name = "core"
urlpatterns = [
    path("", views.home, name="home"),
    path("levels/<str:code>/", views.level_page, name="level"),
    path("levels/<str:code>/<slug:slug>/", views.subject_page, name="subject"),
    path("healthz/", views.health, name="health"),
]
