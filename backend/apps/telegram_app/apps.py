from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class TelegramAppConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.telegram_app"
    label = "telegram_app"
    verbose_name = _("Telegram Mini App")
