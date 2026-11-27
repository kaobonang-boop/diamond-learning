from django.contrib import admin

from .models import StudentSubscription, SubscriptionPlan

admin.site.register(SubscriptionPlan)


@admin.register(StudentSubscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ("user", "plan", "status", "starts_on", "ends_on")
    list_filter = ("status", "plan__level")
    search_fields = ("user__email",)
