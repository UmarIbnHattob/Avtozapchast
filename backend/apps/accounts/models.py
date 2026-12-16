"""Xodimlar (admin va menejerlar). Mijozlar alohida — `customers.Customer` (telefon orqali kiradi)."""

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "admin", _("Administrator")
        MANAGER = "manager", _("Manager")

    role = models.CharField(_("role"), max_length=16, choices=Role.choices, default=Role.MANAGER)
    phone = models.CharField(_("phone"), max_length=32, blank=True)
    telegram_id = models.BigIntegerField(
        _("Telegram ID"), null=True, blank=True, unique=True,
        help_text=_("The manager receives new requests in Telegram and can use the bot's quick buttons."),
    )
    receives_notifications = models.BooleanField(_("receives Telegram notifications"), default=True)

    class Meta:
        verbose_name = _("staff member")
        verbose_name_plural = _("staff")

    def __str__(self):
        return self.get_full_name() or self.username

    @property
    def is_admin_role(self) -> bool:
        return self.is_superuser or self.role == self.Role.ADMIN
