"""Avtomobillar ma'lumotnomasi: tur → marka → model → modifikatsiya."""

from django.db import models
from django.utils.translation import gettext_lazy as _


class VehicleType(models.Model):
    """Yengil, yuk, avtobus, maxsus texnika."""

    code = models.SlugField(_("code"), max_length=32, unique=True)
    name = models.CharField(_("name"), max_length=100)
    sort_order = models.PositiveSmallIntegerField(_("sort order"), default=0)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name = _("vehicle type")
        verbose_name_plural = _("vehicle types")

    def __str__(self):
        return self.name


class Make(models.Model):
    name = models.CharField(_("name"), max_length=100, unique=True)
    vehicle_types = models.ManyToManyField(VehicleType, verbose_name=_("vehicle types"), related_name="makes")
    is_active = models.BooleanField(_("show in lists"), default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("make")
        verbose_name_plural = _("makes")

    def __str__(self):
        return self.name


class VehicleModel(models.Model):
    make = models.ForeignKey(Make, verbose_name=_("make"), on_delete=models.CASCADE, related_name="models")
    vehicle_type = models.ForeignKey(
        VehicleType, verbose_name=_("vehicle type"), on_delete=models.PROTECT, related_name="vehicle_models",
        null=True, blank=True,
    )
    name = models.CharField(_("name"), max_length=100)
    year_from = models.PositiveSmallIntegerField(_("year from"), null=True, blank=True)
    year_to = models.PositiveSmallIntegerField(_("year to"), null=True, blank=True)
    is_active = models.BooleanField(_("show in lists"), default=True)

    class Meta:
        ordering = ["make__name", "name"]
        verbose_name = _("model")
        verbose_name_plural = _("models")
        constraints = [models.UniqueConstraint(fields=["make", "name"], name="uniq_model_make_name")]

    def __str__(self):
        return f"{self.make.name} {self.name}"

    @property
    def years_label(self) -> str:
        if self.year_from and self.year_to:
            return f"{self.year_from}–{self.year_to}"
        if self.year_from:
            return f"{self.year_from}–"
        return ""


class Modification(models.Model):
    """Ixtiyoriy: kam uchraydigan avtomobillarda ko'pincha faqat VIN bo'ladi."""

    class Fuel(models.TextChoices):
        PETROL = "petrol", _("Petrol")
        DIESEL = "diesel", _("Diesel")
        GAS = "gas", _("Gas / petrol")
        HYBRID = "hybrid", _("Hybrid")
        ELECTRIC = "electric", _("Electric")

    class Drive(models.TextChoices):
        FWD = "fwd", _("Front-wheel drive")
        RWD = "rwd", _("Rear-wheel drive")
        AWD = "awd", _("All-wheel drive")

    model = models.ForeignKey(
        VehicleModel, verbose_name=_("model"), on_delete=models.CASCADE, related_name="modifications"
    )
    name = models.CharField(_("name"), max_length=150, blank=True)
    year_from = models.PositiveSmallIntegerField(_("year from"), null=True, blank=True)
    year_to = models.PositiveSmallIntegerField(_("year to"), null=True, blank=True)
    engine_code = models.CharField(_("engine code"), max_length=50, blank=True)
    engine_volume = models.DecimalField(_("engine volume, l"), max_digits=4, decimal_places=1, null=True, blank=True)
    power_hp = models.PositiveSmallIntegerField(_("power, hp"), null=True, blank=True)
    fuel = models.CharField(_("fuel"), max_length=16, choices=Fuel.choices, blank=True)
    transmission = models.CharField(_("transmission"), max_length=50, blank=True)
    drive = models.CharField(_("drive"), max_length=8, choices=Drive.choices, blank=True)
    body = models.CharField(_("body"), max_length=50, blank=True)

    class Meta:
        ordering = ["model", "year_from", "engine_code"]
        verbose_name = _("modification")
        verbose_name_plural = _("modifications")

    def __str__(self):
        parts = [str(self.model)]
        if self.name:
            parts.append(self.name)
        if self.engine_code:
            parts.append(self.engine_code)
        if self.engine_volume:
            parts.append(f"{self.engine_volume} l")
        if self.year_from:
            parts.append(f"{self.year_from}–{self.year_to or ''}")
        return " ".join(parts)
