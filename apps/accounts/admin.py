from django.contrib import admin

from .models import StudentProfile, User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("email", "full_name", "is_active", "is_staff", "date_joined")
    search_fields = ("email", "full_name")
    list_filter = ("is_active", "is_staff")
    exclude = ("password", "user_permissions", "groups")
    readonly_fields = ("last_login", "date_joined")


@admin.register(StudentProfile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "level", "school_name")
    list_filter = ("level",)
    search_fields = ("user__email", "school_name")
