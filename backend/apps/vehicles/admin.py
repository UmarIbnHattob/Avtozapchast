from django.contrib import admin
from modeltranslation.admin import TranslationAdmin

from .models import Make, Modification, VehicleModel, VehicleType


@admin.register(VehicleType)
class VehicleTypeAdmin(TranslationAdmin):
    list_display = ("name", "code", "sort_order")
    list_editable = ("sort_order",)


class VehicleModelInline(admin.TabularInline):
    model = VehicleModel
    extra = 0
    fields = ("name", "vehicle_type", "year_from", "year_to", "is_active")


@admin.register(Make)
class MakeAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active")
    list_filter = ("vehicle_types", "is_active")
    search_fields = ("name",)
    filter_horizontal = ("vehicle_types",)
    inlines = [VehicleModelInline]


class ModificationInline(admin.TabularInline):
    model = Modification
    extra = 0


@admin.register(VehicleModel)
class VehicleModelAdmin(admin.ModelAdmin):
    list_display = ("__str__", "vehicle_type", "year_from", "year_to", "is_active")
    list_filter = ("vehicle_type", "make")
    search_fields = ("name", "make__name")
    autocomplete_fields = ("make",)
    inlines = [ModificationInline]


@admin.register(Modification)
class ModificationAdmin(admin.ModelAdmin):
    list_display = ("__str__", "engine_code", "fuel", "drive")
    list_filter = ("fuel", "drive", "model__make")
    search_fields = ("name", "engine_code", "model__name", "model__make__name")
    autocomplete_fields = ("model",)
