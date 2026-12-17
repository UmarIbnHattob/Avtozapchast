"""Android ilova versiyalari (APK) — admin panelda yuklash va e'lon qilish.

Huquqlar: ega (superuser) — hammasi; "Admins" guruhi — qo'shish, tahrirlash, ko'rish (o'chirish yo'q,
`apps/accounts/roles.py`); menejerlar Django admin'ga umuman kirmaydi.
Yuklangan fayl, ilova turi va versiya raqamlari keyin o'zgartirilmaydi — tahrirlashda faqat "Nima yangi" va
"E'lon qilingan" maydonlari. Yangi versiya — yangi yozuv.
"""

from django.contrib import admin
from django.urls import NoReverseMatch, reverse
from django.utils.html import format_html
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from modeltranslation import settings as mt_settings
from modeltranslation.admin import TranslationAdmin
from modeltranslation.utils import build_localized_fieldname

from .models import AppRelease

IMMUTABLE_FIELDS = ("app", "version_name", "version_code")
INFO_FIELDS = ("apk_file", "sha256_display", "size_display", "download_count", "created_at", "published_at")


@admin.register(AppRelease)
class AppReleaseAdmin(TranslationAdmin):
    list_display = ("__str__", "app", "version_name", "version_code", "is_published", "size_display", "download_count",
                    "created_at")
    list_filter = ("app", "is_published")
    search_fields = ("version_name", "sha256")
    ordering = ("app", "-version_code")
    date_hierarchy = None

    class Media:
        js = ("js/apk_upload_admin.js",)

    def get_fieldsets(self, request, obj=None):
        # "Nima yangi" — 4 tilda (modeltranslation); TranslationAdmin.get_fieldsets get_fields ni hisobga olmaydi
        notes = tuple(build_localized_fieldname("notes", lang) for lang in mt_settings.AVAILABLE_LANGUAGES)
        if obj is None:
            return [(None, {"fields": ("app", "version_name", "version_code", "apk", *notes, "is_published")})]
        return [
            (None, {"fields": (*IMMUTABLE_FIELDS, *notes, "is_published")}),
            (_("File"), {"fields": INFO_FIELDS}),
        ]

    def get_readonly_fields(self, request, obj=None):
        if obj is None:
            return ()
        return (*IMMUTABLE_FIELDS, *INFO_FIELDS)

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "apk" and field is not None:
            # Yuklash jarayoni ko'rsatkichi (js/apk_upload_admin.js) uchun matnlar
            field.widget.attrs.update({
                "accept": ".apk,application/vnd.android.package-archive",
                "data-apk-upload": "",
                "data-i18n-progress": gettext("Uploading: %(percent)s%% — do not close the page."),
                "data-i18n-processing": gettext("Uploaded. Checking the file and calculating the checksum…"),
                "data-i18n-failed": gettext("The upload failed. Check the connection and try again."),
                "data-i18n-selected": gettext("Selected file: %(mb)s MB."),
            })
        return field

    @admin.display(description=_("APK file"))
    def apk_file(self, obj):
        if not obj.apk:
            return "—"
        name = obj.apk.name.rsplit("/", 1)[-1]
        if obj.is_private:
            try:
                url = reverse("manager:app")
            except NoReverseMatch:  # pragma: no cover
                return name
            return format_html('{} · <a href="{}">{}</a>', name, url, gettext("Manager app page"))
        return format_html('<a href="{}" download>{}</a>', obj.apk.url, name)

    @admin.display(description=_("SHA-256"))
    def sha256_display(self, obj):
        return format_html('<code style="word-break: break-all">{}</code>', obj.sha256 or "—")

    @admin.display(description=_("size"), ordering="size")
    def size_display(self, obj):
        return f"{obj.size_mb} MB" if obj.size else "—"

    def delete_model(self, request, obj):
        obj.delete()  # fayl ham o'chiriladi

    def delete_queryset(self, request, queryset):
        for obj in queryset:
            obj.delete()
