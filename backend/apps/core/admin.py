from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from modeltranslation.admin import TranslationAdmin

from apps.core.admin_site import PanelPageMixin

from .models import BusinessSettings, Counter, Holiday, Region


@admin.register(BusinessSettings)
class BusinessSettingsAdmin(PanelPageMixin, TranslationAdmin):
    panel_list = "manager:settings"
    fieldsets = (
        (_("Advance payment"), {"fields": (
            "advance_threshold", "advance_percent_low", "advance_percent_high", "threshold_includes_delivery",
            "advance_includes_shipping",
        )}),
        (_("Cancellation and returns"), {"fields": (
            "cancellation_commission_percent", "return_commission_percent", "return_commission_base",
            "manager_error_return_commission_percent", "refund_shipping_on_defect", "return_period_days",
            "return_period_business_days",
        )}),
        (_("Lead time"), {"fields": ("lead_time_min_days", "lead_time_max_days", "stock_lead_time_min_days",
                                      "stock_lead_time_max_days", "saturday_is_workday")}),
        (_("Prices"), {"fields": ("default_markup_percent", "price_rounding", "quote_valid_days")}),
        (_("Personal data"), {"fields": ("photo_retention_days",)}),
        (_("Contacts"), {"fields": (
            "contact_phone", "telegram_username", "instagram_username", "working_hours", "payment_instructions",
        )}),
        (_("Payment by QR"), {"fields": ("payment_receipt_required",)}),
        (_("Reminders"), {"fields": (
            "reminders_enabled", "reminder_from_hour", "reminder_to_hour", "reminder_new_minutes",
            "reminder_review_hours", "reminder_repeat_hours", "reminder_quote_days", "reminder_expiry_enabled",
        )}),
        (_("Notifications and services"), {"fields": ("sms_notifications_enabled", "auto_currency_rates")}),
    )

    def save_model(self, request, obj, form, change):
        from apps.notifications.payment_watch import watch_payment_details

        with watch_payment_details(request.user):
            super().save_model(request, obj, form, change)

    def has_add_permission(self, request):
        return super().has_add_permission(request) and not BusinessSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Holiday)
class HolidayAdmin(PanelPageMixin, TranslationAdmin):
    panel_list = "manager:holidays"
    list_display = ("date", "name")
    date_hierarchy = "date"
    search_fields = ("name",)


@admin.register(Region)
class RegionAdmin(TranslationAdmin):
    list_display = ("name", "sort_order", "is_active")
    list_editable = ("sort_order", "is_active")


@admin.register(Counter)
class CounterAdmin(admin.ModelAdmin):
    list_display = ("prefix", "year", "value")
    readonly_fields = ("prefix", "year", "value")

    def has_add_permission(self, request):
        return False
