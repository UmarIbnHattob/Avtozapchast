from django.apps import AppConfig
from django.db.models.signals import post_migrate
from django.utils.translation import gettext_lazy as _


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"
    verbose_name = _("Staff")

    def ready(self):
        from .roles import sync_admin_group_post_migrate

        # Har ilova uchun huquqlar yaratilgach "Admins" guruhini to'ldirish (idempotent)
        post_migrate.connect(sync_admin_group_post_migrate, dispatch_uid="accounts_sync_admin_group")
