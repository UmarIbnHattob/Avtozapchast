from django import forms
from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.db.models import Count, Max
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext
from modeltranslation.admin import TranslationAdmin, TranslationTabularInline

from apps.core.utils import latin_to_cyrillic

from .images import TILE_COLOR, validate_part_image
from .models import Brand, Category, Part, PartCross, PartFitment, PartImage

TILE_CSS = "#%02X%02X%02X" % TILE_COLOR


def thumb_html(image: PartImage | None, size: int = 56):
    """Admin uchun kichik rasm (plitka fonida, nisbat saqlangan)."""
    style = (f"width:{size}px;min-width:{size}px;max-width:none;height:{size}px;object-fit:contain;border-radius:8px;background:{TILE_CSS};"
             "display:block")
    if image is None or not image.image:
        return format_html('<span style="{};display:inline-block"></span>', style)
    return format_html('<img src="{}" alt="" width="{}" height="{}" style="{}" loading="lazy">',
                       image.thumb.jpg, size, size, style)


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = ("name", "is_original")
    list_filter = ("is_original",)
    search_fields = ("name",)


class TopGroupFilter(admin.SimpleListFilter):
    """Yuqori guruh bo'yicha filtr (ichki kategoriyalari bilan birga)."""

    title = _("group")
    parameter_name = "group"
    field_path = "tree_path"

    def lookups(self, request, model_admin):
        return [(c.pk, c.name) for c in Category.objects.roots().order_by("sort_order", "pk")]

    def queryset(self, request, queryset):
        if not self.value():
            return queryset
        group = Category.objects.filter(pk=self.value()).first()
        if group is None:
            return queryset.none()
        if self.field_path == "tree_path":
            return queryset.filter(tree_path__startswith=group.tree_path)
        return queryset.filter(category__tree_path__startswith=group.tree_path)


class PartGroupFilter(TopGroupFilter):
    field_path = "category__tree_path"


@admin.register(Category)
class CategoryAdmin(TranslationAdmin):
    list_display = ("tree_name", "slug", "icon_display", "parts_total", "is_active", "sort_order")
    list_display_links = ("tree_name",)
    list_editable = ("is_active", "sort_order")
    list_filter = (TopGroupFilter, "level", "is_active", "icon")
    search_fields = (
        "slug", "name_uz", "name_uz_cyrl", "name_ru", "name_en",
        "keywords_uz", "keywords_uz_cyrl", "keywords_ru", "keywords_en",
    )
    prepopulated_fields = {"slug": ("name_en",)}
    autocomplete_fields = ("parent",)
    ordering = ("tree_path",)
    list_per_page = 300
    readonly_fields = ("level",)
    fieldsets = (
        (None, {"fields": ("name", "slug", "parent", "icon", "sort_order", "is_active", "level")}),
        (_("Search"), {"fields": ("keywords",)}),
        (_("Description"), {"fields": ("description",), "classes": ("collapse",)}),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("parent__parent").annotate(_parts=Count("parts"))

    @admin.display(description=_("name"), ordering="tree_path")
    def tree_name(self, obj):
        indent = "\u2003" * obj.level  # em-bo'shliq — daraxt ko'rinishi
        marker = "" if obj.level == 0 else "└ "
        if obj.level == 0:
            return format_html("<strong>{}</strong>", obj.name)
        return format_html("{}{}{}", indent, marker, obj.name)

    @admin.display(description=_("icon"))
    def icon_display(self, obj):
        if obj.icon:
            return obj.icon
        return format_html('<span style="opacity:.55">{} ({})</span>', obj.icon_name, _("inherited"))

    @admin.display(description=_("parts"), ordering="_parts")
    def parts_total(self, obj):
        return obj._parts or "—"


class PartImageInlineFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        primary = [
            f for f in self.forms
            if getattr(f, "cleaned_data", None) and not f.cleaned_data.get("DELETE") and f.cleaned_data.get("is_primary")
        ]
        if len(primary) > 1:
            raise ValidationError(_("Only one photo can be the main photo."))


class PartImageInline(TranslationTabularInline):
    model = PartImage
    formset = PartImageInlineFormSet
    extra = 0
    fields = ("preview", "image", "is_primary", "sort_order", "alt")
    readonly_fields = ("preview",)

    class Media:
        js = ("catalog/admin/part_images.js",)

    @admin.display(description=_("preview"))
    def preview(self, obj):
        return thumb_html(obj if obj and obj.pk else None, 96)


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.FileField):
    """Bir nechta rasmni birdan yuklash (har biri alohida tekshiriladi)."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        items = data if isinstance(data, (list, tuple)) else ([data] if data else [])
        files, errors = [], []
        for item in items:
            if not item:
                continue
            uploaded = single(item, initial)
            try:
                validate_part_image(uploaded)
            except ValidationError as exc:
                errors.extend(f"{uploaded.name}: {message}" for message in exc.messages)
                continue
            files.append(uploaded)
        if errors:
            raise ValidationError(errors)
        return files


class PartAdminForm(forms.ModelForm):
    upload_images = MultipleImageField(
        label=_("Add photos"), required=False,
        help_text=_("You can select several photos at once. Best: the whole part on a plain light background. "
                    "Photos are brought to the same size automatically; the first one becomes the main photo."),
    )

    class Meta:
        model = Part
        fields = "__all__"


class PartImageCountFilter(admin.SimpleListFilter):
    title = _("photos")
    parameter_name = "photos"

    def lookups(self, request, model_admin):
        return [("yes", _("With photos")), ("no", _("Without photos"))]

    def queryset(self, request, queryset):
        if self.value() == "yes":
            return queryset.filter(images__isnull=False).distinct()
        if self.value() == "no":
            return queryset.filter(images__isnull=True)
        return queryset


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
    form = PartAdminForm
    list_display = ("photo", "number", "brand", "name", "category", "in_stock", "show_in_catalog", "approx_price")
    list_display_links = ("photo", "number")
    list_filter = ("in_stock", "show_in_catalog", "brand__is_original", PartGroupFilter, PartImageCountFilter, "vehicle_type")
    list_editable = ("in_stock", "show_in_catalog")
    search_fields = ("number", "number_clean", "name_uz", "name_ru", "name_en", "brand__name")
    autocomplete_fields = ("brand", "category")
    readonly_fields = ("number_clean", "created_at", "updated_at")
    inlines = [PartImageInline, PartFitmentInline, PartCrossInline]
    # Eng kerakli maydonlar birinchi; kirillcha nom va tavsif bo'sh qolsa, lotinchadan avtomatik to'ladi
    fieldsets = (
        (None, {"fields": ("brand", "number", "name_uz", "name_ru", "category", "upload_images",
                           "in_stock", "show_in_catalog", "approx_price")}),
        (_("Description"), {"fields": ("description_uz", "description_ru")}),
        (_("Cyrillic and English texts"), {
            "classes": ("collapse",),
            "description": _("Leave the Cyrillic fields empty: they are filled in from the Latin text."),
            "fields": ("name_uz_cyrl", "name_en", "description_uz_cyrl", "description_en")}),
        (_("Additional"), {
            "classes": ("collapse",),
            "fields": ("vehicle_type", "weight_kg", "number_clean", "created_at", "updated_at")}),
    )

    def get_changeform_initial_data(self, request):
        return {"show_in_catalog": True, **super().get_changeform_initial_data(request)}

    def save_model(self, request, obj, form, change):
        for field in ("name", "description"):
            if not getattr(obj, f"{field}_uz_cyrl"):
                setattr(obj, f"{field}_uz_cyrl", latin_to_cyrillic(getattr(obj, f"{field}_uz") or ""))
        super().save_model(request, obj, form, change)

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("brand", "category").prefetch_related("images")

    @admin.display(description=_("photo"))
    def photo(self, obj):
        return thumb_html(obj.main_image, 48)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        files = form.cleaned_data.get("upload_images") or []
        if not files:
            return
        part = form.instance
        order = (part.images.aggregate(m=Max("sort_order"))["m"] or 0) + 10
        for index, uploaded in enumerate(files):
            PartImage.objects.create(part=part, image=uploaded, sort_order=order + index * 10)
        self.message_user(
            request,
            ngettext("%(count)d photo added.", "%(count)d photos added.", len(files)) % {"count": len(files)},
            messages.SUCCESS,
        )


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
