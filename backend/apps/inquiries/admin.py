from django.contrib import admin

from .models import Inquiry, InquiryItem, Quote


class InquiryItemInline(admin.StackedInline):
    model = InquiryItem
    extra = 0


@admin.register(Inquiry)
class InquiryAdmin(admin.ModelAdmin):
    list_display = ("number", "customer", "channel", "status", "vehicle_label", "vin", "manager", "created_at")
    list_filter = ("status", "channel", "region")
    search_fields = ("number", "vin", "customer__phone", "customer__name", "items__name", "items__part_number")
    readonly_fields = ("number", "token", "created_at", "updated_at", "quoted_at", "closed_at", "photos_purged_at")
    autocomplete_fields = ("customer", "make", "model", "modification")
    date_hierarchy = "created_at"
    inlines = [InquiryItemInline]


@admin.register(Quote)
class QuoteAdmin(admin.ModelAdmin):
    list_display = ("item", "kind", "brand_name", "part_number", "supplier", "cost", "currency", "sale_price", "valid_until")
    list_filter = ("kind", "currency", "supplier")
    search_fields = ("part_number", "brand_name", "item__inquiry__number")
    autocomplete_fields = ("part",)
    raw_id_fields = ("item",)
