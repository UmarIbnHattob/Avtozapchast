from django.contrib import admin

from .models import AIUsage


@admin.register(AIUsage)
class AIUsageAdmin(admin.ModelAdmin):
    """Faqat ko'rish: jurnal yozuvlari tizim tomonidan yaratiladi (matn saqlanmaydi, faqat raqamlar)."""

    list_display = (
        "created_at", "task", "provider", "model", "input_tokens", "output_tokens", "estimated_cost_usd",
        "success", "latency_ms",
    )
    list_filter = ("success", "task", "model", "date")
    date_hierarchy = "date"
    search_fields = ("model", "provider", "error")
    readonly_fields = [f.name for f in AIUsage._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
