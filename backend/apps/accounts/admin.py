from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.translation import gettext_lazy as _

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "first_name", "last_name", "role", "telegram_id", "is_active")
    list_filter = ("role", "is_active", "is_staff")
    fieldsets = BaseUserAdmin.fieldsets + (
        (_("Work"), {"fields": ("role", "phone", "telegram_id", "receives_notifications")}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        (_("Work"), {"fields": ("role", "phone", "telegram_id")}),
    )
