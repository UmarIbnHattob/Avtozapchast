"""Mijozlar, garaj va telefon orqali kirish.

Shaxsiy ma'lumot minimal yig'iladi: telefon, ism, viloyat, manzil (docs/06-huquqiy-va-moliyaviy.md).
"""

import datetime as dt
import secrets

from django.contrib.auth.hashers import check_password, make_password
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import Region
from apps.vehicles.models import Make, Modification, VehicleModel, VehicleType


class Customer(models.Model):
    class Type(models.TextChoices):
        DRIVER = "driver", _("Driver")
        WORKSHOP = "workshop", _("Workshop")

    phone = models.CharField(_("phone"), max_length=20, unique=True, null=True, blank=True)
    name = models.CharField(_("name"), max_length=150, blank=True)
    language = models.CharField(_("language"), max_length=8, default="uz")
    telegram_id = models.BigIntegerField(_("Telegram ID"), unique=True, null=True, blank=True)
    # Telegram ID faqat tasdiqlangan kontakt (Telegram o'zi tasdiqlagan telefon) orqali bog'lanadi
    telegram_verified_at = models.DateTimeField(_("Telegram verified"), null=True, blank=True, editable=False)
    telegram_username = models.CharField(_("Telegram username"), max_length=64, blank=True)
    instagram_username = models.CharField(_("Instagram username"), max_length=64, blank=True)
    customer_type = models.CharField(_("customer type"), max_length=16, choices=Type.choices, default=Type.DRIVER)
    workshop_name = models.CharField(_("workshop name"), max_length=150, blank=True)
    discount_percent = models.DecimalField(
        _("agreed discount, %"), max_digits=5, decimal_places=2, default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text=_("For workshops by agreement."),
    )
    region = models.ForeignKey(Region, verbose_name=_("region"), on_delete=models.SET_NULL, null=True, blank=True)
    city = models.CharField(_("district / city"), max_length=100, blank=True)
    address = models.CharField(_("address"), max_length=255, blank=True)
    consent_at = models.DateTimeField(_("personal data consent given"), null=True, blank=True)
    manager_note = models.TextField(_("manager note"), blank=True)
    created_at = models.DateTimeField(_("created"), auto_now_add=True)
    last_login_at = models.DateTimeField(_("last login"), null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("customer")
        verbose_name_plural = _("customers")

    def __str__(self):
        label = self.name or self.workshop_name or self.phone or self.instagram_username or f"#{self.pk}"
        if self.phone and label != self.phone:
            return f"{label} ({self.phone})"
        return label

    def save(self, *args, **kwargs):
        if not self.phone:
            self.phone = None
        super().save(*args, **kwargs)

    @property
    def is_workshop(self) -> bool:
        return self.customer_type == self.Type.WORKSHOP


class GarageVehicle(models.Model):
    """Ro'yxatdan o'tgan mijozning garaji. Ro'yxatdan o'tmagan mijozda garaj faqat brauzerda saqlanadi."""

    customer = models.ForeignKey(Customer, verbose_name=_("customer"), on_delete=models.CASCADE, related_name="garage")
    title = models.CharField(_("name"), max_length=150, blank=True)
    vehicle_type = models.ForeignKey(VehicleType, verbose_name=_("vehicle type"), on_delete=models.SET_NULL, null=True, blank=True)
    make = models.ForeignKey(Make, verbose_name=_("make"), on_delete=models.SET_NULL, null=True, blank=True)
    model = models.ForeignKey(VehicleModel, verbose_name=_("model"), on_delete=models.SET_NULL, null=True, blank=True)
    modification = models.ForeignKey(Modification, verbose_name=_("modification"), on_delete=models.SET_NULL, null=True, blank=True)
    year = models.PositiveSmallIntegerField(_("year"), null=True, blank=True)
    vin = models.CharField(_("VIN"), max_length=20, blank=True)
    is_primary = models.BooleanField(_("selected"), default=False)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["-is_primary", "-created_at"]
        verbose_name = _("garage vehicle")
        verbose_name_plural = _("garage")

    def __str__(self):
        return self.display_name

    @property
    def display_name(self) -> str:
        if self.title:
            return self.title
        parts = [p for p in (self.make and self.make.name, self.model and self.model.name, self.year and str(self.year)) if p]
        return " ".join(parts) or self.vin or str(_("Vehicle"))

    def as_dict(self) -> dict:
        return {
            "id": self.pk,
            "title": self.display_name,
            "make": self.make_id,
            "model": self.model_id,
            "year": self.year,
            "vin": self.vin,
            "primary": self.is_primary,
        }


class PhoneLoginCode(models.Model):
    """SMS (yoki Telegram) orqali yuborilgan bir martalik kirish kodi. Kod xeshlangan holda saqlanadi."""

    MAX_ATTEMPTS = 5
    LIFETIME_MINUTES = 10

    phone = models.CharField(max_length=20, db_index=True)
    code_hash = models.CharField(max_length=128)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = _("login code")
        verbose_name_plural = _("login codes")

    @classmethod
    def issue(cls, phone: str) -> tuple["PhoneLoginCode", str]:
        code = f"{secrets.randbelow(1_000_000):06d}"
        obj = cls.objects.create(phone=phone, code_hash=make_password(code))
        return obj, code

    @property
    def is_expired(self) -> bool:
        return timezone.now() - self.created_at > dt.timedelta(minutes=self.LIFETIME_MINUTES)

    def verify(self, code: str) -> bool:
        if self.used_at or self.is_expired or self.attempts >= self.MAX_ATTEMPTS:
            return False
        self.attempts += 1
        ok = check_password(code.strip(), self.code_hash)
        if ok:
            self.used_at = timezone.now()
        self.save(update_fields=["attempts", "used_at"])
        return ok


class TelegramLoginToken(models.Model):
    """Telegram orqali kirish: sayt token yaratadi → mijoz botda kontaktini ulashadi →
    bot tokenni tasdiqlaydi → sayt sahifasi mijozni kiritadi."""

    LIFETIME_MINUTES = 10

    token = models.CharField(max_length=64, unique=True)
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    used_at = models.DateTimeField(null=True, blank=True)
    # Fishingdan himoya: bot kontakt tasdiqlangach bir martalik kod beradi, u sayt sahifasida kiritiladi.
    # Begona brauzerdagi havolani bosgan odam kodni o'zi yubormasa, hujumchi kira olmaydi.
    code_hash = models.CharField(max_length=128, blank=True)
    code_attempts = models.PositiveSmallIntegerField(default=0)

    MAX_CODE_ATTEMPTS = 5

    @classmethod
    def issue(cls) -> "TelegramLoginToken":
        return cls.objects.create(token=secrets.token_urlsafe(24))

    def set_code(self) -> str:
        """Yangi 6 xonali kod (xeshi saqlanadi). Chaqiruvchi `save()` qiladi."""
        code = f"{secrets.randbelow(1_000_000):06d}"
        self.code_hash = make_password(code)
        self.code_attempts = 0
        return code

    def verify_code(self, code: str) -> bool:
        """Kodni tekshiradi (urinishlar soni cheklangan). To'g'ri bo'lsa token ishlatilgan deb belgilanadi."""
        if self.used_at or self.is_expired or not self.code_hash or self.code_attempts >= self.MAX_CODE_ATTEMPTS:
            return False
        self.code_attempts += 1
        ok = check_password((code or "").strip(), self.code_hash)
        if ok:
            self.used_at = timezone.now()
        self.save(update_fields=["code_attempts", "used_at"])
        return ok

    @property
    def is_expired(self) -> bool:
        return timezone.now() - self.created_at > dt.timedelta(minutes=self.LIFETIME_MINUTES)
