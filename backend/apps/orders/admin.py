from django.contrib import admin

from .models import Order, OrderCancellation, OrderItem, OrderStatusLog, Payment, ReturnRequest, Shipment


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


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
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
        # Qatorlar (soni/narxi) yoki yetkazish narxi o'zgargan bo'lsa — summalar va oldindan to'lov qayta hisoblanadi
        from .services import recalculate_totals

        recalculate_totals(form.instance)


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
