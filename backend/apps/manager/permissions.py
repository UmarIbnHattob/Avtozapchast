"""Menejer paneliga kirish huquqi: faqat faol xodimlar (is_staff) — ega, admin yoki menejer.

- staff_required — barcha xodimlar;
- admin_required — ega, administrator va menejer (huquqlari bir xil: biznes sozlamalari va h.k.);
- owner_required — faqat sayt egasi (xodimlarni boshqarish).
"""

from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.urls import reverse


def is_panel_user(user) -> bool:
    return bool(user and user.is_authenticated and user.is_active and user.is_staff)


def is_owner(user) -> bool:
    return is_panel_user(user) and bool(getattr(user, "is_owner", False))


def staff_required(view):
    """Xodim bo'lmagan (yoki kirmagan) foydalanuvchini menejer kirish sahifasiga yuboradi."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not is_panel_user(request.user):
            return redirect_to_login(request.get_full_path(), reverse("manager:login"))
        return view(request, *args, **kwargs)

    return wrapper


def admin_required(view):
    """Boshqaruv sahifalari (sozlamalar, to'lov kartalari): ega, administrator va menejer."""

    @wraps(view)
    @staff_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_admin_role:
            raise PermissionDenied("admin")  # 403 sahifasida "Ega va administratorlar" (apps/core/views.py)
        return view(request, *args, **kwargs)

    return wrapper


def owner_required(view):
    """Faqat sayt egasi uchun (xodim qo'shish, rolini o'zgartirish, bloklash)."""

    @wraps(view)
    @staff_required
    def wrapper(request, *args, **kwargs):
        if not is_owner(request.user):
            raise PermissionDenied("owner")
        return view(request, *args, **kwargs)

    return wrapper
