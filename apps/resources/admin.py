from django.contrib import admin

from .models import Resource, ResourceType

admin.site.register(ResourceType)


@admin.register(Resource)
class ResourceAdmin(admin.ModelAdmin):
    list_display = ("title", "subject", "resource_type", "year", "is_published", "is_free")
    list_filter = ("is_published", "is_free", "resource_type", "subject__level")
    search_fields = ("title",)
