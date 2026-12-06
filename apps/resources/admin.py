from django.contrib import admin

from .models import Resource, ResourceType, Topic

admin.site.register(ResourceType)
admin.site.register(Topic)


@admin.register(Resource)
class ResourceAdmin(admin.ModelAdmin):
    list_display = ("title", "subject", "resource_type", "year", "is_published", "is_free")
    list_filter = ("is_published", "is_free", "resource_type", "subject__level")
    search_fields = ("title",)
