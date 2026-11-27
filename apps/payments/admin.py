from django.contrib import admin

from .models import PaymentTransaction, WebhookEvent


class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PaymentTransaction)
class PaymentAdmin(ReadOnly):
    list_display = ("created_at", "user", "provider", "amount", "currency", "status")
    list_filter = ("status", "provider")
    search_fields = ("user__email", "provider_reference")


admin.site.register(WebhookEvent, ReadOnly)
