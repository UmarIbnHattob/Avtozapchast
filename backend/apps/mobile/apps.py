from django.apps import AppConfig


class MobileConfig(AppConfig):
    """PWA (manifest, service worker, offline sahifa) va native ilovalar (App Links / Universal Links)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.mobile"
    verbose_name = "Mobil ilova"
