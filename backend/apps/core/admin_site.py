"""Bitta panel: Django admin bo'limlari (katalog, narx qoidalari, sahifalar ...) menejer paneli ichida ochiladi.

Manzil — `/manager/boshqaruv/...` (config/urls.py), kirish va chiqish — menejer panelniki, bo'limlar ro'yxati — "Yana"
sahifasi (apps/manager/menu.py). Eski `/admin/...` havolalari shu yerga yo'naltiriladi. Menejer panelida o'z sahifasi bor
modellar (xodimlar, sozlamalar, buyurtmalar ...) uchun admin ro'yxati ochilmaydi — `PanelPageMixin`.
"""

from django.contrib.admin import AdminSite
from django.contrib.admin.options import IS_POPUP_VAR
from django.contrib.auth import REDIRECT_FIELD_NAME
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache


class PanelAdminSite(AdminSite):
    enable_nav_sidebar = False  # menyu — panelning umumiy pastki / chap menyusi

    def has_permission(self, request):
        """Ega, administrator va menejer; bo'limlar bo'yicha cheklov — guruh huquqlari (accounts/roles.py)."""
        return super().has_permission(request) and bool(getattr(request.user, "is_admin_role", False))

    @method_decorator(never_cache)
    def login(self, request, extra_context=None):
        """Alohida kirish sahifasi yo'q: menejer panelining kirish sahifasi (urinishlar cheklovi ham o'sha yerda)."""
        from apps.manager.permissions import is_panel_user

        next_url = request.GET.get(REDIRECT_FIELD_NAME) or reverse("manager:dashboard")
        if not is_panel_user(request.user):
            return redirect_to_login(next_url, reverse("manager:login"))
        if not self.has_permission(request):
            raise PermissionDenied("admin")  # kirgan, lekin roli yetmaydi: qayta kirish so'ralmaydi
        if not url_has_allowed_host_and_scheme(next_url, {request.get_host()}, request.is_secure()):
            next_url = reverse("manager:dashboard")
        return redirect(next_url)

    def logout(self, request, extra_context=None):
        from apps.manager.views import logout_view

        return logout_view(request)

    def index(self, request, extra_context=None):
        return redirect("manager:more")

    def app_index(self, request, app_label, extra_context=None):
        return redirect("manager:more")


class PanelPageMixin:
    """Menejer panelida o'z sahifasi bor model: ro'yxat (va berilgan bo'lsa yozuv) o'sha yerda ochiladi.

    Tanlash oynasi (raw_id, `_popup`) va yozuvni tahrirlash shakli o'z holicha ishlaydi.
    """

    panel_list = ""
    panel_object = ""

    def changelist_view(self, request, extra_context=None):
        if request.method == "GET" and IS_POPUP_VAR not in request.GET:
            return redirect(self.panel_list)
        return super().changelist_view(request, extra_context)

    def panel_object_url(self, obj) -> str:
        if obj is not None and obj.pk and self.panel_object:
            return reverse(self.panel_object, kwargs={"pk": obj.pk})
        return reverse(self.panel_list)

    def render_change_form(self, request, context, add=False, change=False, form_url="", obj=None):
        context["panel_back_url"] = self.panel_object_url(obj)
        return super().render_change_form(request, context, add=add, change=change, form_url=form_url, obj=obj)

    def response_post_save_change(self, request, obj):
        return redirect(self.panel_object_url(obj))
