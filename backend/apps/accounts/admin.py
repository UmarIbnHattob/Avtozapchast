"""Xodimlar Django admin'da: qo'shish, tahrirlash, o'chirish — faqat sayt egasi.

Admin va menejer hech kimning hisobini o'zgartira olmaydi (o'z profilini faqat ko'radi; parolini
/admin/password_change/ da almashtiradi). Superuser va guruh huquqlari roldan kelib chiqadi (`User.save`),
shuning uchun ular shaklda tahrirlanmaydi. Django admin'ga faqat ega va adminlar kiradi.
"""

from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group
from django.utils.translation import gettext_lazy as _

from .models import User


def is_owner(request) -> bool:
    user = getattr(request, "user", None)
    return bool(user and user.is_authenticated and user.is_active and getattr(user, "is_owner", False))


# --- Django admin'ga kirish: faqat ega va adminlar (menejerlar — faqat menejer paneli) ---------------------

_base_has_permission = admin.site.has_permission


def _admin_site_has_permission(request):
    return _base_has_permission(request) and bool(getattr(request.user, "is_admin_role", False))


admin.site.has_permission = _admin_site_has_permission


class OwnerOnlyMixin:
    """Qo'shish/tahrirlash/o'chirish — faqat ega."""

    def has_module_permission(self, request):
        return is_owner(request)

    def has_add_permission(self, request):
        return is_owner(request)

    def has_change_permission(self, request, obj=None):
        return is_owner(request)

    def has_delete_permission(self, request, obj=None):
        return is_owner(request)


@admin.register(User)
class UserAdmin(OwnerOnlyMixin, BaseUserAdmin):
    list_display = ("username", "first_name", "last_name", "role", "telegram_id", "receives_notifications",
                    "is_active")
    list_filter = ("role", "is_active", "receives_notifications")
    search_fields = ("username", "first_name", "last_name", "phone", "telegram_id")
    readonly_fields = ("is_staff", "is_superuser", "groups", "last_login", "date_joined")
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        (_("Personal info"), {"fields": ("first_name", "last_name", "email")}),
        (_("Work"), {"fields": ("role", "phone", "telegram_id", "receives_notifications")}),
        (_("Access"), {"fields": ("is_active", "is_staff", "is_superuser", "groups")}),
        (_("Important dates"), {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        (_("Work"), {"fields": ("first_name", "role", "phone", "telegram_id")}),
    )

    def has_view_permission(self, request, obj=None):
        # Ega — hammasini; boshqa xodim — faqat o'z profilini (faqat o'qish)
        if is_owner(request):
            return True
        return obj is not None and obj.pk == request.user.pk

    def has_delete_permission(self, request, obj=None):
        # Ega o'zini o'chira olmaydi (egalikni `create_manager --owner --transfer-owner` bilan o'tkazadi)
        return is_owner(request) and not (obj is not None and obj.is_owner)

    def get_readonly_fields(self, request, obj=None):
        fields = list(super().get_readonly_fields(request, obj))
        if obj is not None and obj.is_owner:
            # Ega o'z rolini o'zgartirmaydi va o'zini bloklamaydi
            fields += ["role", "is_active"]
        return fields

    def formfield_for_choice_field(self, db_field, request, **kwargs):
        if db_field.name == "role":
            # Ikkinchi ega yaratib bo'lmaydi
            kwargs["choices"] = [(value, label) for value, label in User.Role.choices if value != User.Role.OWNER]
        return super().formfield_for_choice_field(db_field, request, **kwargs)

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if obj is None and "role" in form.base_fields:
            form.base_fields["role"].initial = User.Role.MANAGER
        return form

    def save_model(self, request, obj, form, change):
        if not change:
            obj.is_staff = True  # barcha xodimlar menejer paneliga kiradi
        super().save_model(request, obj, form, change)

    def delete_queryset(self, request, queryset):
        # Ommaviy o'chirishda ham ega o'chirilmaydi
        super().delete_queryset(request, queryset.exclude(role=User.Role.OWNER))


# Guruhlar va ularning huquqlari — faqat ega (aks holda admin o'ziga huquq qo'sha olardi)
admin.site.unregister(Group)


@admin.register(Group)
class GroupAdmin(OwnerOnlyMixin, BaseGroupAdmin):
    def has_view_permission(self, request, obj=None):
        return is_owner(request)
