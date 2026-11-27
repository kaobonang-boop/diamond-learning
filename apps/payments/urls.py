from django.urls import path

from . import views

app_name = "payments"
urlpatterns = [
    path("checkout/<int:plan_id>/", views.checkout, name="checkout"),
    path("return/<uuid:pk>/", views.payment_return, name="return"),
    path("cancelled/<uuid:pk>/", views.payment_cancelled, name="cancelled"),
    path("sandbox/<uuid:pk>/", views.sandbox, name="sandbox"),
    path("webhook/<slug:provider>/", views.webhook, name="webhook"),
]
