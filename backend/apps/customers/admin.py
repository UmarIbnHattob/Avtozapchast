from django.contrib import admin

from .models import Customer, GarageVehicle


class GarageInline(admin.TabularInline):
    model = GarageVehicle
    extra = 0
    autocomplete_fields = ("make", "model")


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("__str__", "phone", "customer_type", "region", "discount_percent", "telegram_id", "created_at")
    list_filter = ("customer_type", "region")
    search_fields = ("phone", "name", "workshop_name", "instagram_username", "telegram_username")
    readonly_fields = ("created_at", "last_login_at", "consent_at")
    inlines = [GarageInline]
