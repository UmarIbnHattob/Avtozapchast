from django.contrib import admin
from django.utils.translation import gettext_lazy as _
from modeltranslation.admin import TranslationAdmin

from apps.core.admin_site import PanelPageMixin

from .models import Inquiry, InquiryItem, Quote, ReplyTemplate


class InquiryItemInline(admin.StackedInline):
    model = InquiryItem
    extra = 0


@admin.register(Inquiry)
class InquiryAdmin(PanelPageMixin, admin.ModelAdmin):
    panel_list = "manager:inquiry_list"
    panel_object = "manager:inquiry"
    list_display = ("number", "customer", "channel", "status", "vehicle_label", "vin", "manager", "created_at")
    list_filter = ("status", "channel", "region")
    search_fields = ("number", "vin", "customer__phone", "customer__name", "items__name", "items__part_number")
    readonly_fields = ("number", "token", "created_at", "updated_at", "quoted_at", "closed_at", "photos_purged_at")
    autocomplete_fields = ("customer", "make", "model", "modification")
    date_hierarchy = "created_at"
    inlines = [InquiryItemInline]


@admin.register(Quote)
class QuoteAdmin(admin.ModelAdmin):
    list_display = (
        "item", "kind", "brand_name", "part_number", "supplier", "cost", "currency", "sale_price",
        "shipping_method", "shipping_price", "shipping_cost", "valid_until",
    )
    list_filter = ("kind", "shipping_method", "currency", "supplier")
    fieldsets = (
        (None, {"fields": ("item", "part", "kind", "brand_name", "part_number", "note")}),
        (_("Part price"), {"fields": ("supplier", "cost", "currency", "rate", "markup_percent", "sale_price")}),
        (_("Shipping from abroad"), {"fields": (
            "shipping_method", "shipping_note", "weight_kg", "shipping_cost", "shipping_price",
            "lead_time_min", "lead_time_max",
        )}),
        (None, {"fields": ("valid_until", "created_by")}),
    )
    search_fields = ("part_number", "brand_name", "item__inquiry__number")
    autocomplete_fields = ("part",)
    raw_id_fields = ("item",)


@admin.register(ReplyTemplate)
class ReplyTemplateAdmin(TranslationAdmin):
    """Tayyor savollar: "Yana" → "Tayyor savollar". Mijozga uning tilidagi matn boradi."""

    list_display = ("title", "text", "is_active", "sort_order")
    list_editable = ("is_active", "sort_order")
    fieldsets = ((None, {"fields": ("title", "text", "sort_order", "is_active")}),)
