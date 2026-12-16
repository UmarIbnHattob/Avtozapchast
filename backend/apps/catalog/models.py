"""Qismlar katalogi — ilgari topilgan qismlar xotirasi va yordamchi katalog.

Kalit: `brand + number_clean` (bir raqam turli ishlab chiqaruvchida turli qism bo'lishi mumkin).
"""

from django.db import models
from django.contrib.postgres.indexes import GinIndex
from django.urls import reverse
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from apps.core.utils import clean_part_number
from apps.vehicles.models import Make, Modification, VehicleModel, VehicleType


class Brand(models.Model):
    name = models.CharField(_("name"), max_length=100, unique=True)
    is_original = models.BooleanField(
        _("original manufacturer (OEM)"), default=False,
        help_text=_("For example Toyota, Mercedes-Benz. Aftermarket brands (Bosch, Mann) — off."),
    )

    class Meta:
        ordering = ["name"]
        verbose_name = _("brand")
        verbose_name_plural = _("brands")

    def __str__(self):
        return self.name


class Category(models.Model):
    parent = models.ForeignKey(
        "self", verbose_name=_("parent category"), on_delete=models.CASCADE, null=True, blank=True,
        related_name="children",
    )
    name = models.CharField(_("name"), max_length=150)
    slug = models.SlugField(_("slug"), max_length=160, unique=True)
    sort_order = models.PositiveSmallIntegerField(_("sort order"), default=0)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name = _("category")
        verbose_name_plural = _("categories")

    def __str__(self):
        return f"{self.parent} → {self.name}" if self.parent_id else self.name


class Part(models.Model):
    brand = models.ForeignKey(Brand, verbose_name=_("brand"), on_delete=models.PROTECT, related_name="parts")
    number = models.CharField(_("part number"), max_length=64)
    number_clean = models.CharField(_("cleaned number"), max_length=64, editable=False, db_index=True)
    name = models.CharField(_("name"), max_length=255)
    description = models.TextField(_("description"), blank=True)
    category = models.ForeignKey(
        Category, verbose_name=_("category"), on_delete=models.SET_NULL, null=True, blank=True, related_name="parts"
    )
    vehicle_type = models.ForeignKey(
        VehicleType, verbose_name=_("vehicle type"), on_delete=models.SET_NULL, null=True, blank=True,
        related_name="parts",
    )
    show_in_catalog = models.BooleanField(
        _("show in catalog"), default=False,
        help_text=_("Shown to customers as an example of parts we bring."),
    )
    approx_price = models.BigIntegerField(
        _("approximate price, so'm"), null=True, blank=True,
        help_text=_("Shown as 'approximately'. Empty = 'price on request'."),
    )
    weight_kg = models.DecimalField(_("weight, kg"), max_digits=8, decimal_places=3, null=True, blank=True)
    created_at = models.DateTimeField(_("created"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated"), auto_now=True)

    class Meta:
        ordering = ["brand__name", "number_clean"]
        verbose_name = _("part")
        verbose_name_plural = _("parts")
        constraints = [models.UniqueConstraint(fields=["brand", "number_clean"], name="uniq_part_brand_number")]
        indexes = [GinIndex(fields=["number_clean"], name="part_number_trgm", opclasses=["gin_trgm_ops"])]

    def __str__(self):
        return f"{self.brand.name} {self.number} — {self.name}"

    def save(self, *args, **kwargs):
        self.number = self.number.strip()
        self.number_clean = clean_part_number(self.number)
        super().save(*args, **kwargs)

    @property
    def slug(self) -> str:
        return slugify(f"{self.brand.name}-{self.number_clean}") or "part"

    def get_absolute_url(self):
        return reverse("catalog:part", kwargs={"pk": self.pk, "slug": self.slug})

    @property
    def main_image(self):
        images = list(self.images.all())
        return images[0] if images else None

    def analogs(self):
        """Ikki tomonlama analoglar ro'yxati."""
        forward = Part.objects.filter(cross_as_analog__part=self)
        backward = Part.objects.filter(cross_as_part__analog=self)
        return (forward | backward).distinct().select_related("brand")


def part_image_path(instance, filename):
    return f"parts/{instance.part_id or 'new'}/{filename}"


class PartImage(models.Model):
    part = models.ForeignKey(Part, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(_("image"), upload_to=part_image_path)
    sort_order = models.PositiveSmallIntegerField(_("sort order"), default=0)

    class Meta:
        ordering = ["sort_order", "id"]
        verbose_name = _("part image")
        verbose_name_plural = _("part images")

    def __str__(self):
        return self.image.name


class PartCross(models.Model):
    """Analoglar (kross). Ikki tomonlama ishlatiladi."""

    class Source(models.TextChoices):
        MANUAL = "manual", _("Entered by manager")
        ORDER = "order", _("From an order")
        CATALOG = "catalog", _("From a catalogue")

    class Confidence(models.TextChoices):
        VERIFIED = "verified", _("Verified")
        PROBABLE = "probable", _("Probable")

    part = models.ForeignKey(Part, verbose_name=_("part"), on_delete=models.CASCADE, related_name="cross_as_part")
    analog = models.ForeignKey(
        Part, verbose_name=_("analog"), on_delete=models.CASCADE, related_name="cross_as_analog"
    )
    source = models.CharField(_("source"), max_length=16, choices=Source.choices, default=Source.MANUAL)
    confidence = models.CharField(
        _("confidence"), max_length=16, choices=Confidence.choices, default=Confidence.PROBABLE
    )

    class Meta:
        verbose_name = _("analog")
        verbose_name_plural = _("analogs")
        constraints = [
            models.UniqueConstraint(fields=["part", "analog"], name="uniq_part_cross"),
            models.CheckConstraint(condition=~models.Q(part=models.F("analog")), name="part_cross_not_self"),
        ]

    def __str__(self):
        return f"{self.part.number} ↔ {self.analog.number}"


class PartFitment(models.Model):
    """Moslik: qism qaysi avtomobilga to'g'ri kelgani tasdiqlangan."""

    part = models.ForeignKey(Part, verbose_name=_("part"), on_delete=models.CASCADE, related_name="fitments")
    make = models.ForeignKey(Make, verbose_name=_("make"), on_delete=models.CASCADE, related_name="fitments")
    model = models.ForeignKey(
        VehicleModel, verbose_name=_("model"), on_delete=models.CASCADE, null=True, blank=True,
        related_name="fitments", help_text=_("Empty = fits all models of the make."),
    )
    modification = models.ForeignKey(
        Modification, verbose_name=_("modification"), on_delete=models.CASCADE, null=True, blank=True,
        related_name="fitments",
    )
    year_from = models.PositiveSmallIntegerField(_("year from"), null=True, blank=True)
    year_to = models.PositiveSmallIntegerField(_("year to"), null=True, blank=True)
    vin = models.CharField(_("VIN"), max_length=20, blank=True, help_text=_("VIN of the car it was confirmed on."))
    note = models.CharField(_("note"), max_length=255, blank=True)

    class Meta:
        verbose_name = _("fitment")
        verbose_name_plural = _("fitments")

    def __str__(self):
        target = self.modification or self.model or self.make
        return f"{self.part.number} → {target}"

    def save(self, *args, **kwargs):
        if self.modification_id and not self.model_id:
            self.model_id = self.modification.model_id
        if self.model_id and not self.make_id:
            self.make_id = self.model.make_id
        super().save(*args, **kwargs)
