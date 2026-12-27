"""Xodimlar (ega, admin va menejerlar). Mijozlar alohida — `customers.Customer` (telefon orqali kiradi).

Rollar:
- owner (ega) — yagona; superuser. Faqat u xodim qo'shadi, rolini o'zgartiradi, o'chiradi/bloklaydi.
- admin va manager (menejer) — huquqlari BIR XIL: so'rovlar, buyurtmalar, katalog, biznes sozlamalari, to'lov kartalari,
  yetkazib beruvchilar ("Admins" guruhi orqali Django admin huquqlari). Superuser EMAS, xodimlarni boshqarmaydi.
"""

from django.contrib.auth.models import AbstractUser, UserManager
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from .roles import ADMIN_GROUP_NAME, STAFF_ROLES


class StaffUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        # `createsuperuser` — sayt egasini yaratadi (superuser faqat ega bo'la oladi)
        extra_fields.setdefault("role", User.Role.OWNER)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    class Role(models.TextChoices):
        OWNER = "owner", _("Owner")
        ADMIN = "admin", _("Administrator")
        MANAGER = "manager", _("Manager")

    role = models.CharField(_("role"), max_length=16, choices=Role.choices, default=Role.MANAGER)
    phone = models.CharField(_("phone"), max_length=32, blank=True)
    telegram_id = models.BigIntegerField(
        _("Telegram ID"), null=True, blank=True, unique=True,
        help_text=_("The manager receives new requests in Telegram and can use the bot's quick buttons."),
    )
    receives_notifications = models.BooleanField(_("receives Telegram notifications"), default=True)

    objects = StaffUserManager()

    class Meta:
        verbose_name = _("staff member")
        verbose_name_plural = _("staff")
        constraints = [
            # Ega faqat bitta bo'ladi (bazada ham kafolatlanadi)
            models.UniqueConstraint(fields=["role"], condition=Q(role="owner"), name="accounts_user_single_owner"),
        ]

    def __str__(self):
        return self.get_full_name() or self.username

    @property
    def is_owner(self) -> bool:
        return self.role == self.Role.OWNER

    @property
    def is_admin_role(self) -> bool:
        """Boshqaruv huquqi: ega, administrator va menejer (kirish uchun `is_staff` ham kerak — manager/permissions.py)."""
        return self.is_superuser or self.is_owner or self.role in STAFF_ROLES

    def clean(self):
        super().clean()
        if self.role == self.Role.OWNER:
            if User.objects.filter(role=self.Role.OWNER).exclude(pk=self.pk).exists():
                raise ValidationError({"role": _("The site already has an owner. There can be only one owner.")})
            if not self.is_active:
                raise ValidationError({"is_active": _("The owner account cannot be deactivated.")})
        if self.telegram_id is not None and self.telegram_id <= 0:
            raise ValidationError({"telegram_id": _(
                "Telegram ID must be a positive number (a personal account ID, not a group chat)."
            )})

    def save(self, *args, **kwargs):
        # Huquqlar roldan kelib chiqadi: superuser — faqat ega; barcha xodimlar menejer paneliga kiradi (is_staff)
        if self.role == self.Role.OWNER:
            self.is_superuser = True
            self.is_staff = True
        else:
            self.is_superuser = False
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "role" in update_fields:
            kwargs["update_fields"] = set(update_fields) | {"is_superuser", "is_staff"}
        super().save(*args, **kwargs)
        if update_fields is None or "role" in update_fields:
            self.sync_role_groups()

    def sync_role_groups(self):
        """Administrator va menejer — "Admins" guruhida (Django admin huquqlari); ega guruhga kirmaydi."""
        from django.contrib.auth.models import Group

        group = Group.objects.filter(name=ADMIN_GROUP_NAME).first()
        if group is None:
            return
        if self.role in STAFF_ROLES:
            self.groups.add(group)
        else:
            self.groups.remove(group)
