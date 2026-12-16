"""Menejer paneliga kirish huquqi: faqat faol xodimlar (is_staff) — menejer yoki admin."""

from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.urls import reverse


def is_panel_user(user) -> bool:
    return bool(user and user.is_authenticated and user.is_active and user.is_staff)


def staff_required(view):
    """Xodim bo'lmagan (yoki kirmagan) foydalanuvchini menejer kirish sahifasiga yuboradi."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not is_panel_user(request.user):
            return redirect_to_login(request.get_full_path(), reverse("manager:login"))
        return view(request, *args, **kwargs)

    return wrapper


def admin_required(view):
    """Faqat admin roli uchun (sozlamalar, katalog, yetkazib beruvchilar)."""

    @wraps(view)
    @staff_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_admin_role:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper
