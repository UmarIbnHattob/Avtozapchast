"""Administrator va menejerlarning umumiy guruhi va uning Django admin huquqlari.

Biznes egasi qarori (2026-12-28): administrator va menejer huquqlari bir xil — ikkalasi ham "Admins" guruhida turadi.
Ular superuser emas: Django admin'da faqat shu ro'yxatdagi huquqlar bilan ishlaydi.
Xodimlar (accounts.User) va guruhlar (auth.Group) bu ro'yxatda yo'q — ularni faqat ega boshqaradi.
Guruh ma'lumot migratsiyasida yaratiladi va har `migrate` dan keyin to'ldiriladi (yangi modellar huquqi qo'shilsa).
"""

ADMIN_GROUP_NAME = "Admins"
STAFF_ROLES = ("admin", "manager")  # shu guruhdagi rollar; ega — superuser, guruhga kirmaydi

_FULL = ("add", "change", "delete", "view")
_EDIT = ("add", "change", "view")
_WORK = ("change", "view")
_VIEW = ("view",)

# app_label -> {model_name: amallar}
ADMIN_GROUP_PERMISSIONS = {
    "core": {"businesssettings": _WORK, "holiday": _FULL, "region": _EDIT, "counter": _VIEW},
    "catalog": {
        "brand": _FULL, "category": _FULL, "part": _FULL, "partimage": _FULL, "partcross": _FULL,
        "partfitment": _FULL,
    },
    "suppliers": {"supplier": _FULL, "countrylogistics": _FULL, "currencyrate": _FULL, "pricerule": _FULL},
    "vehicles": {"vehicletype": _EDIT, "make": _FULL, "vehiclemodel": _FULL, "modification": _FULL},
    "pages": {"page": _FULL},
    "customers": {"customer": _WORK, "garagevehicle": _VIEW},
    "inquiries": {"inquiry": _WORK, "inquiryitem": _WORK, "quote": _WORK, "replytemplate": _FULL},
    "notifications": {"reminderlog": _VIEW},
    "orders": {
        "order": _WORK, "orderitem": _WORK, "orderstatuslog": _VIEW, "payment": _WORK, "shipment": _WORK,
        "ordercancellation": _WORK, "returnrequest": _WORK, "paymentqr": _FULL, "paymentclaim": _VIEW,
    },
    # Saytdan yuklab olinadigan Android ilovalar (APK): yuklash va e'lon qilish; o'chirish — faqat ega
    "mobile": {"apprelease": _EDIT},
}


def admin_permission_codenames() -> list[tuple[str, str]]:
    """[(app_label, codename), ...] — masalan ("core", "change_businesssettings")."""
    return [
        (app_label, f"{action}_{model}")
        for app_label, models in ADMIN_GROUP_PERMISSIONS.items()
        for model, actions in models.items()
        for action in actions
    ]


def sync_admin_group(group_model, permission_model, user_model=None):
    """Guruhni yaratadi va ro'yxatdagi huquqlarni qo'shadi (faqat qo'shadi — idempotent).
    Migratsiyada tarixiy modellar, `post_migrate` da haqiqiy modellar bilan chaqiriladi."""
    from django.db.models import Q

    group, _created = group_model.objects.get_or_create(name=ADMIN_GROUP_NAME)
    condition = Q(pk__in=[])
    for app_label, codename in admin_permission_codenames():
        condition |= Q(content_type__app_label=app_label, codename=codename)
    group.permissions.add(*permission_model.objects.filter(condition))
    if user_model is not None:
        for user in user_model.objects.filter(role__in=STAFF_ROLES).exclude(groups=group):
            user.groups.add(group)
    return group


def sync_admin_group_post_migrate(sender, using="default", **kwargs):
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group, Permission
    from django.db import DEFAULT_DB_ALIAS

    if using != DEFAULT_DB_ALIAS:
        return
    sync_admin_group(Group, Permission, get_user_model())
