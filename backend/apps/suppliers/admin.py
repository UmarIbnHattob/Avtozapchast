from django.contrib import admin

from .models import CountryLogistics, CurrencyRate, PriceRule, Supplier


@admin.register(Supplier)
class SupplierAdmin(admin.ModelAdmin):
    list_display = ("name", "country", "currency", "lead_time_min", "lead_time_max", "reliability", "is_active")
    list_filter = ("country", "currency", "is_active")
    search_fields = ("name", "contact")


@admin.register(CountryLogistics)
class CountryLogisticsAdmin(admin.ModelAdmin):
    list_display = ("country", "cost_per_kg", "currency", "note")


@admin.register(CurrencyRate)
class CurrencyRateAdmin(admin.ModelAdmin):
    list_display = ("date", "currency", "rate", "source")
    list_filter = ("currency", "source")
    date_hierarchy = "date"


@admin.register(PriceRule)
class PriceRuleAdmin(admin.ModelAdmin):
    list_display = ("name", "country", "category", "markup_percent", "min_profit", "is_active")
    list_filter = ("country", "is_active")
