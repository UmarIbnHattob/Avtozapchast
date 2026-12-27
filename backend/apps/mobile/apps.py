from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class MobileConfig(AppConfig):
    """PWA (manifest, service worker, offline sahifa) va native ilovalar (App Links / Universal Links)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.mobile"
    verbose_name = _("Mobile app")
