from django.contrib import admin

from .models import ReminderLog


@admin.register(ReminderLog)
class ReminderLogAdmin(admin.ModelAdmin):
    """Faqat ko'rish: jurnalni eslatma vazifasi o'zi yuritadi."""

    list_display = ("kind", "object_id", "count", "last_sent_at")
    list_filter = ("kind",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
