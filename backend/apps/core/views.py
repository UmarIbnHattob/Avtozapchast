"""Umumiy xato sahifalari: 403 (ruxsat yo'q) — menejer panelida panel qobig'ida, saytda mijoz qobig'ida."""

from django.shortcuts import render
from django.urls import Resolver404, resolve

from apps.manager.permissions import is_panel_user

# PermissionDenied("owner") / PermissionDenied("admin") — sahifa kimga ochiq (manager/permissions.py)
ACCESS_LEVELS = ("owner", "admin")


def _is_manager_path(request) -> bool:
    try:
        match = resolve(request.path_info)
    except Resolver404:
        return False
    return match.namespace == "manager" or match.namespace.startswith("manager:")


def permission_denied(request, exception=None):
    """handler403: Django'ning yalang'och inglizcha "403 Forbidden" sahifasi o'rniga tarjima qilingan sahifa."""
    level = str(exception) if exception is not None and str(exception) in ACCESS_LEVELS else ""
    template = "manager/403.html" if _is_manager_path(request) and is_panel_user(request.user) else "403.html"
    return render(request, template, {"access_level": level}, status=403)
