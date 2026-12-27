from django.contrib.admin.apps import AdminConfig


class PanelAdminConfig(AdminConfig):
    """INSTALLED_APPS da `django.contrib.admin` o'rniga: panelga qo'shilgan admin (apps/core/admin_site.py)."""

    default_site = "apps.core.admin_site.PanelAdminSite"
