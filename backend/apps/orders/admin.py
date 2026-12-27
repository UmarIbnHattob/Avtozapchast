from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from modeltranslation.admin import TranslationAdmin

from apps.core.admin_site import PanelPageMixin
from apps.notifications.payment_watch import watch_payment_details

from .models import (
    Order, OrderCancellation, OrderItem, OrderStatusLog, Payment, PaymentClaim, PaymentQR, ReturnRequest, Shipment,
)


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    raw_id_fields = ("quote", "part")


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0
    can_delete = False  # moliyaviy yozuv o'chirilmaydi — xato to'lov "bekor qilindi" holatiga o'tkaziladi


class ShipmentInline(admin.TabularInline):
    model = Shipment
    extra = 0


class StatusLogInline(admin.TabularInline):
    model = OrderStatusLog
    extra = 0
    readonly_fields = ("status", "changed_by", "note", "created_at")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False  # tarix o'zi yoziladi


@admin.register(Order)
class OrderAdmin(PanelPageMixin, admin.ModelAdmin):
    panel_list = "manager:order_list"
    panel_object = "manager:order"
    list_display = (
        "number", "customer", "status", "goods_total", "shipping_total", "delivery_fee", "total", "advance_amount",
        "expected_to", "created_at",
    )
    list_filter = ("status", "delivery_method", "region")
    search_fields = ("number", "customer__phone", "customer__name", "inquiry__number")
    readonly_fields = ("number", "token", "created_at", "updated_at", "closed_at")
    autocomplete_fields = ("customer",)
    raw_id_fields = ("inquiry",)
    date_hierarchy = "created_at"
    inlines = [OrderItemInline, PaymentInline, ShipmentInline, StatusLogInline]

    def has_delete_permission(self, request, obj=None):
        # Buyurtma bilan birga to'lov, bekor qilish va qaytarish yozuvlari ham o'chib ketardi (CASCADE)
        return False

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # Qatorlar (soni/narxi) yoki yetkazish narxi o'zgargan bo'lsa — summalar qayta hisoblanadi. Oldindan to'lov
        # faqat hali hech narsa to'lanmagan bo'lsa va buyurtmadagi qoidalar surati bo'yicha (joriy sozlama emas)
        from .services import recalculate_totals

        recalculate_totals(form.instance, recompute_advance=True)


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("order", "kind", "method", "amount", "status", "paid_at")
    list_filter = ("kind", "method", "status")
    search_fields = ("order__number", "transaction_id")
    date_hierarchy = "paid_at"
    raw_id_fields = ("order",)

    def has_delete_permission(self, request, obj=None):
        return False  # xato to'lov "bekor qilindi" holatiga o'tkaziladi


@admin.register(OrderCancellation)
class OrderCancellationAdmin(admin.ModelAdmin):
    list_display = ("order", "advance_paid", "travel_costs", "commission_amount", "refund_amount", "refunded_at")
    raw_id_fields = ("order",)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ReturnRequest)
class ReturnRequestAdmin(admin.ModelAdmin):
    list_display = ("order_item", "quantity", "reason", "status", "shipping_amount", "refund_amount", "created_at")
    list_filter = ("reason", "status")
    raw_id_fields = ("order_item",)


@admin.register(Shipment)
class ShipmentAdmin(admin.ModelAdmin):
    list_display = ("order", "method", "carrier_name", "carrier_phone", "vehicle_plate", "sent_at")
    raw_id_fields = ("order",)


@admin.register(PaymentQR)
class PaymentQRAdmin(PanelPageMixin, TranslationAdmin):
    panel_list = "manager:payment_qrs"
    list_display = ("title", "provider", "recipient_name", "card_number", "sort_order", "is_active")
    list_editable = ("sort_order", "is_active")
    list_filter = ("provider", "is_active")

    # Rekvizit o'zgarsa — egaga xabar (notifications/payment_watch.py)
    def save_model(self, request, obj, form, change):
        with watch_payment_details(request.user):
            super().save_model(request, obj, form, change)

    def delete_model(self, request, obj):
        with watch_payment_details(request.user):
            super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        with watch_payment_details(request.user):
            super().delete_queryset(request, queryset)


@admin.register(PaymentClaim)
class PaymentClaimAdmin(PanelPageMixin, admin.ModelAdmin):
    """Mijozning QR to'lov xabarlari. Tasdiqlash / rad etish — menejer panelida (to'lov qoidalari servisda)."""

    panel_list = "manager:payment_claims"
    list_display = ("order", "amount", "method", "status", "created_at", "decided_by")
    list_filter = ("status", "method")
    search_fields = ("order__number", "order__customer__phone")
    date_hierarchy = "created_at"
    raw_id_fields = ("order", "payment")
    fields = (
        "order", "amount", "qr", "method", "receipt_link", "comment", "status", "reject_reason", "payment",
        "decided_by", "decided_at", "created_at", "receipt_purged_at",
    )
    readonly_fields = (
        "order", "amount", "qr", "method", "receipt_link", "comment", "status", "reject_reason", "payment",
        "decided_by", "decided_at", "created_at", "receipt_purged_at",
    )

    @admin.display(description=_("receipt"))
    def receipt_link(self, obj):
        # Chek shaxsiy saqlash joyida — faqat xodimlar uchun ko'rinish orqali ochiladi
        if not obj.receipt:
            return "—"
        url = reverse("manager:private_file", kwargs={"kind": "receipt", "pk": obj.pk})
        return format_html('<a href="{}" target="_blank" rel="noopener">{}</a>', url, _("Open"))

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
