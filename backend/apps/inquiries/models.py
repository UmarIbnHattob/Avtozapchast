"""So'rovlar (murojaatlar) — biznes markazi: so'rov → qismlar → variantlar (takliflar)."""

import secrets

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.catalog.models import Part
from apps.core.models import Counter, Region
from apps.core.utils import PrivateUploadPath, clean_part_number, private_storage, validate_image_size
from apps.customers.models import Customer
from apps.suppliers.models import Currency, Supplier
from apps.vehicles.models import Make, Modification, VehicleModel, VehicleType


def new_token() -> str:
    return secrets.token_urlsafe(18)


class Channel(models.TextChoices):
    SITE = "site", _("Website")
    TELEGRAM = "telegram", _("Telegram")
    PHONE = "phone", _("Phone")
    INSTAGRAM = "instagram", _("Instagram")


class Inquiry(models.Model):
    class Status(models.TextChoices):
        NEW = "new", _("New")
        IN_REVIEW = "in_review", _("Being reviewed")
        NEEDS_INFO = "needs_info", _("Clarification needed")
        QUOTED = "quoted", _("Prices sent")
        ACCEPTED = "accepted", _("Accepted — order created")
        NOT_FOUND = "not_found", _("Not found")
        REJECTED = "rejected", _("Declined by customer")

    class RejectReason(models.TextChoices):
        PRICE = "price", _("Price")
        LEAD_TIME = "lead_time", _("Lead time")
        OTHER = "other", _("Other")

    class ContactMethod(models.TextChoices):
        CALL = "call", _("Phone call")
        TELEGRAM = "telegram", _("Telegram")

    OPEN_STATUSES = (Status.NEW, Status.IN_REVIEW, Status.NEEDS_INFO, Status.QUOTED)
    CLOSED_STATUSES = (Status.ACCEPTED, Status.NOT_FOUND, Status.REJECTED)

    number = models.CharField(_("number"), max_length=20, unique=True, editable=False)
    token = models.CharField(_("secret link code"), max_length=32, unique=True, default=new_token, editable=False)
    customer = models.ForeignKey(
        Customer, verbose_name=_("customer"), on_delete=models.PROTECT, related_name="inquiries"
    )
    channel = models.CharField(_("channel"), max_length=16, choices=Channel.choices, default=Channel.SITE)
    status = models.CharField(_("status"), max_length=16, choices=Status.choices, default=Status.NEW, db_index=True)
    language = models.CharField(_("language"), max_length=8, default="uz")

    # Avtomobil
    vin = models.CharField(_("VIN or frame number"), max_length=20, blank=True, db_index=True)
    vehicle_type = models.ForeignKey(
        VehicleType, verbose_name=_("vehicle type"), on_delete=models.SET_NULL, null=True, blank=True
    )
    make = models.ForeignKey(Make, verbose_name=_("make"), on_delete=models.SET_NULL, null=True, blank=True)
    model = models.ForeignKey(VehicleModel, verbose_name=_("model"), on_delete=models.SET_NULL, null=True, blank=True)
    modification = models.ForeignKey(
        Modification, verbose_name=_("modification"), on_delete=models.SET_NULL, null=True, blank=True
    )
    vehicle_text = models.CharField(
        _("vehicle (text)"), max_length=200, blank=True,
        help_text=_("Make and model as written by the customer, if not in the list."),
    )
    year = models.PositiveSmallIntegerField(_("year"), null=True, blank=True)
    engine = models.CharField(_("engine"), max_length=100, blank=True)
    registration_photo = models.ImageField(
        _("vehicle registration photo"), storage=private_storage, upload_to=PrivateUploadPath("registration"),
        blank=True, validators=[validate_image_size],
    )

    # Aloqa
    region = models.ForeignKey(Region, verbose_name=_("region"), on_delete=models.SET_NULL, null=True, blank=True)
    contact_method = models.CharField(
        _("preferred contact"), max_length=16, choices=ContactMethod.choices, default=ContactMethod.CALL
    )
    customer_comment = models.TextField(_("customer comment"), blank=True)
    # Shu so'rov holati yuboriladigan Telegram chat (bot havolasi yoki botdagi so'rov orqali obuna).
    # Mijoz yozuviga Telegram bog'lanmaydi — chat faqat SHU so'rov xabarlarini oladi.
    notify_chat_id = models.BigIntegerField(_("Telegram chat for updates"), null=True, blank=True, editable=False)

    # Menejer
    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name=_("manager"), on_delete=models.SET_NULL, null=True, blank=True,
        related_name="inquiries",
    )
    manager_note = models.TextField(_("internal note"), blank=True)
    clarification_message = models.TextField(_("what to clarify"), blank=True)
    reject_reason = models.CharField(_("decline reason"), max_length=16, choices=RejectReason.choices, blank=True)
    reject_note = models.CharField(_("decline comment"), max_length=255, blank=True)

    created_at = models.DateTimeField(_("created"), default=timezone.now, db_index=True)
    updated_at = models.DateTimeField(_("updated"), auto_now=True)
    quoted_at = models.DateTimeField(_("prices sent"), null=True, blank=True)
    closed_at = models.DateTimeField(_("closed"), null=True, blank=True)
    photos_purged_at = models.DateTimeField(_("photos deleted"), null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("request")
        verbose_name_plural = _("requests")

    def __str__(self):
        return self.number

    def save(self, *args, **kwargs):
        if not self.number:
            self.number = Counter.next_number("Z")
        super().save(*args, **kwargs)

    def get_public_url(self):
        return reverse("inquiries:public", kwargs={"token": self.token})

    def get_manager_url(self):
        return reverse("manager:inquiry", kwargs={"pk": self.pk})

    @property
    def vehicle_label(self) -> str:
        parts = []
        if self.make:
            parts.append(self.make.name)
        if self.model:
            parts.append(self.model.name)
        if not parts and self.vehicle_text:
            parts.append(self.vehicle_text)
        if self.year:
            parts.append(str(self.year))
        if self.engine:
            parts.append(self.engine)
        return " ".join(parts)

    @property
    def vehicle_note(self) -> str:
        """Mijoz avtomobil haqida yozgan matn — sarlavhada (marka, model, yil) ko'rinmaydigan so'zi bo'lsa.
        Masalan, "Toyota Camry 70 gibrid 2018": "70 gibrid" menejerga ham ko'rinishi kerak."""
        shown = set(self.vehicle_label.lower().replace(",", " ").split())
        words = self.vehicle_text.lower().replace(",", " ").split()
        return self.vehicle_text if any(w not in shown for w in words) else ""

    @property
    def is_open(self) -> bool:
        return self.status in self.OPEN_STATUSES

    @property
    def can_customer_choose(self) -> bool:
        return self.status == self.Status.QUOTED

    def set_status(self, status, save=True):
        self.status = status
        now = timezone.now()
        if status == self.Status.QUOTED:
            self.quoted_at = now
        if status in self.CLOSED_STATUSES:
            self.closed_at = self.closed_at or now
        else:
            self.closed_at = None
        if save:
            self.save(update_fields=["status", "quoted_at", "closed_at", "updated_at"])


class InquiryItem(models.Model):
    inquiry = models.ForeignKey(Inquiry, verbose_name=_("request"), on_delete=models.CASCADE, related_name="items")
    name = models.CharField(_("part name"), max_length=255)
    part_number = models.CharField(_("part number (if known)"), max_length=64, blank=True)
    quantity = models.PositiveSmallIntegerField(_("quantity"), default=1)
    note = models.CharField(_("comment"), max_length=500, blank=True)
    photo = models.ImageField(
        _("photo of the old part"), storage=private_storage, upload_to=PrivateUploadPath("items"),
        blank=True, validators=[validate_image_size],
    )

    class Meta:
        ordering = ["id"]
        verbose_name = _("requested part")
        verbose_name_plural = _("requested parts")

    def __str__(self):
        return f"{self.name} × {self.quantity}"


class ShippingMethod(models.TextChoices):
    """Chet eldan olib kelish usuli (kargo turi). Narx va muddat shu usulga bog'liq."""

    AIR = "air", _("Air cargo")
    ROAD = "road", _("Road cargo (truck)")
    RAIL = "rail", _("Rail cargo")
    SEA = "sea", _("Sea cargo")
    EXPRESS = "express", _("Courier express (DHL, FedEx etc.)")
    OTHER = "other", _("Other")
    # Qism omborimizda bor: chet eldan olib kelinmaydi, olib kelish narxi har doim 0
    STOCK = "stock", _("In stock (from our warehouse)")


class Quote(models.Model):
    """Menejerning variant (taklifi). Yetkazib beruvchi va tannarx mijozga ko'rsatilmaydi.

    Qism narxi (`sale_price`, 1 dona) va chet eldan olib kelish narxi (`shipping_price`, butun qator uchun)
    alohida: mijoz uchun variant summasi = sale_price × soni + shipping_price. Bitta qism uchun turli olib
    kelish usullari (avia / avtokargo ...) alohida variant sifatida qo'shiladi, mijoz bittasini tanlaydi.
    """

    class Kind(models.TextChoices):
        ORIGINAL = "original", _("Original")
        ANALOG = "analog", _("Analog")
        USED = "used", _("Used (contract)")

    ShippingMethod = ShippingMethod

    item = models.ForeignKey(InquiryItem, verbose_name=_("requested part"), on_delete=models.CASCADE, related_name="quotes")
    part = models.ForeignKey(Part, verbose_name=_("catalog part"), on_delete=models.SET_NULL, null=True, blank=True)
    kind = models.CharField(_("type"), max_length=16, choices=Kind.choices, default=Kind.ORIGINAL)
    brand_name = models.CharField(_("brand"), max_length=100, blank=True)
    part_number = models.CharField(_("part number"), max_length=64, blank=True)
    # Narx tarixi shu raqam bo'yicha topiladi (saqlashda to'ldiriladi)
    number_clean = models.CharField(_("cleaned number"), max_length=64, blank=True, editable=False, db_index=True)

    supplier = models.ForeignKey(
        Supplier, verbose_name=_("supplier"), on_delete=models.SET_NULL, null=True, blank=True
    )
    cost = models.DecimalField(_("cost price (1 pc)"), max_digits=14, decimal_places=2, default=0)
    currency = models.CharField(_("currency"), max_length=3, choices=Currency.choices, default=Currency.USD)
    rate = models.DecimalField(_("rate"), max_digits=14, decimal_places=4, default=1)
    markup_percent = models.DecimalField(_("markup, %"), max_digits=6, decimal_places=2, default=0)
    # Faqat qism narxi (olib kelish narxisiz)
    sale_price = models.BigIntegerField(_("part price (1 pc), so'm"))

    # Chet eldan olib kelish (mijozga alohida summa sifatida ko'rsatiladi)
    shipping_method = models.CharField(
        _("shipping method"), max_length=16, choices=ShippingMethod.choices, blank=True, default=""
    )
    shipping_note = models.CharField(
        _("shipping comment"), max_length=100, blank=True,
        help_text=_("For example, the cargo company or route. Shown to the customer."),
    )
    weight_kg = models.DecimalField(
        _("weight (1 pc), kg"), max_digits=8, decimal_places=3, null=True, blank=True,
        help_text=_("Optional. Used to suggest the shipping cost from the country logistics rate."),
    )
    shipping_cost = models.BigIntegerField(
        _("shipping cost (all pcs), so'm"), default=0,
        help_text=_("Internal: what the cargo company charges us. Not shown to the customer."),
    )
    shipping_price = models.BigIntegerField(
        _("shipping price for the customer (all pcs), so'm"), default=0,
        help_text=_("Shown to the customer separately from the part price."),
    )

    lead_time_min = models.PositiveSmallIntegerField(_("lead time from, business days"))
    lead_time_max = models.PositiveSmallIntegerField(_("lead time to, business days"))
    valid_until = models.DateField(_("price valid until"))
    note = models.CharField(_("note for the customer"), max_length=255, blank=True)

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=_("created by"), on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["item", "sale_price"]
        verbose_name = _("price offer")
        verbose_name_plural = _("price offers")

    def __str__(self):
        return f"{self.get_kind_display()} {self.brand_name} {self.part_number} — {self.sale_price}"

    def save(self, *args, **kwargs):
        self.number_clean = clean_part_number(self.part_number)
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "part_number" in update_fields:
            kwargs["update_fields"] = {*update_fields, "number_clean"}
        super().save(*args, **kwargs)

    @property
    def is_expired(self) -> bool:
        return self.valid_until < timezone.localdate()

    @property
    def shipping_label(self) -> str:
        """Mijozga ko'rsatiladigan olib kelish usuli: "Avia kargo · izoh"."""
        label = str(self.get_shipping_method_display()) if self.shipping_method else ""
        return " · ".join(x for x in (label, self.shipping_note) if x)

    @property
    def line_total(self) -> int:
        """Qism narxi × soni (olib kelish narxisiz) — tovar summasi."""
        return self.sale_price * self.item.quantity

    @property
    def customer_total(self) -> int:
        """Mijoz uchun shu variant summasi: tovar + chet eldan olib kelish."""
        return self.line_total + (self.shipping_price or 0)

    @property
    def goods_cost_total(self) -> int:
        """Ichki hisob: qism tannarxi so'mda × soni (olib kelish xarajatisiz)."""
        from decimal import ROUND_HALF_UP, Decimal

        unit = Decimal(str(self.cost or 0)) * Decimal(str(self.rate or 0))
        unit = unit.quantize(Decimal(1), rounding=ROUND_HALF_UP)
        return int(unit) * self.item.quantity

    @property
    def cost_uzs_total(self) -> int:
        """Ichki hisob: qism tannarxi × soni + olib kelish xarajati (so'mda)."""
        return self.goods_cost_total + (self.shipping_cost or 0)

    @property
    def goods_profit(self) -> int:
        return self.line_total - self.goods_cost_total

    @property
    def shipping_profit(self) -> int:
        return (self.shipping_price or 0) - (self.shipping_cost or 0)

    @property
    def profit_total(self) -> int:
        return self.customer_total - self.cost_uzs_total


class ReplyTemplate(models.Model):
    """Tayyor savol: menejer "Mijozdan aniqlik kerak" da bitta bosishda tanlaydi, mijozga uning tilida boradi."""

    title = models.CharField(
        _("button text"), max_length=60, help_text=_("Short name that managers see on the button.")
    )
    text = models.TextField(_("message to the customer"), max_length=500)
    sort_order = models.PositiveSmallIntegerField(_("sort order"), default=0)
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        ordering = ["sort_order", "pk"]
        verbose_name = _("ready question")
        verbose_name_plural = _("ready questions")

    def __str__(self):
        return self.title

    def text_for(self, language: str) -> str:
        """Matn mijoz tilida; shu tilda yozilmagan bo'lsa — o'zbekcha."""
        code = (language or settings.LANGUAGE_CODE).lower().replace("-", "_")
        return getattr(self, f"text_{code}", "") or self.text_uz or self.text
