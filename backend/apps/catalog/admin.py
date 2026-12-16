from django.contrib import admin
from modeltranslation.admin import TranslationAdmin

from .models import Brand, Category, Part, PartCross, PartFitment, PartImage


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = ("name", "is_original")
    list_filter = ("is_original",)
    search_fields = ("name",)


@admin.register(Category)
class CategoryAdmin(TranslationAdmin):
    list_display = ("name", "parent", "slug", "sort_order")
    list_editable = ("sort_order",)
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name_uz",)}


class PartImageInline(admin.TabularInline):
    model = PartImage
    extra = 0


class PartFitmentInline(admin.TabularInline):
    model = PartFitment
    extra = 0
    autocomplete_fields = ("make", "model", "modification")


class PartCrossInline(admin.TabularInline):
    model = PartCross
    fk_name = "part"
    extra = 0
    autocomplete_fields = ("analog",)


@admin.register(Part)
class PartAdmin(TranslationAdmin):
    list_display = ("number", "brand", "name", "category", "show_in_catalog", "approx_price")
    list_filter = ("show_in_catalog", "brand__is_original", "category", "vehicle_type")
    list_editable = ("show_in_catalog",)
    search_fields = ("number", "number_clean", "name_uz", "name_ru", "name_en", "brand__name")
    autocomplete_fields = ("brand", "category")
    readonly_fields = ("number_clean", "created_at", "updated_at")
    inlines = [PartImageInline, PartFitmentInline, PartCrossInline]


@admin.register(PartCross)
class PartCrossAdmin(admin.ModelAdmin):
    list_display = ("part", "analog", "source", "confidence")
    list_filter = ("source", "confidence")
    autocomplete_fields = ("part", "analog")
    search_fields = ("part__number_clean", "analog__number_clean")


@admin.register(PartFitment)
class PartFitmentAdmin(admin.ModelAdmin):
    list_display = ("part", "make", "model", "modification", "year_from", "year_to")
    list_filter = ("make",)
    autocomplete_fields = ("part", "make", "model", "modification")
    search_fields = ("part__number_clean", "vin")
