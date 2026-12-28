"""Umumiy modellar: biznes sozlamalari, bayram kunlari, viloyatlar, raqamlash hisoblagichi."""

from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import IntegrityError, models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .utils import clean_social_username

PERCENT_VALIDATORS = [MinValueValidator(0), MaxValueValidator(100)]


class BusinessSettings(models.Model):
    """Biznes qoidalari — yagona yozuv (pk=1).

    CLAUDE.md talabi: oldindan to'lov chegarasi va foizlari, komissiyalar, muddatlar,
    ustama kodda qattiq yozilmaydi — barchasi shu yerda va admin panelda o'zgartiriladi.
    Ochiq savollar (docs/08-ochiq-savollar.md) ham shu yerda sozlama sifatida qoldirilgan.
    """

    CACHE_KEY = "core:business_settings"

    # Oldindan to'lov
    advance_threshold = models.BigIntegerField(
        _("advance payment threshold, so'm"),
        default=50_000_000,
        help_text=_(
            "Goods total (without shipping and delivery) up to and including this amount uses the lower percent."
        ),
    )
    advance_percent_low = models.PositiveSmallIntegerField(
        _("advance percent up to threshold"), default=30, validators=PERCENT_VALIDATORS
    )
    advance_percent_high = models.PositiveSmallIntegerField(
        _("advance percent above threshold"), default=50, validators=PERCENT_VALIDATORS
    )
    # Maydon nomi tarixiy: endi chet eldan olib kelish (shipping) va viloyatga yetkazish ikkalasini bildiradi
    threshold_includes_delivery = models.BooleanField(
        _("include shipping and regional delivery in the threshold"),
        default=False,
        help_text=_(
            "Owner's decision: off — the threshold is checked against the goods total only. "
            "On — shipping from abroad and delivery to the region are added to the goods total "
            "when choosing the lower or the higher percent."
        ),
    )
    advance_includes_shipping = models.BooleanField(
        _("advance payment also covers shipping from abroad"),
        default=False,
        help_text=_(
            "Off (owner's decision): the advance percent is taken from the goods total only; shipping from abroad "
            "and delivery to the region are paid with the remaining balance. On — the advance percent is taken "
            "from goods + shipping from abroad."
        ),
    )

    # Bekor qilish va qaytarish
    cancellation_commission_percent = models.PositiveSmallIntegerField(
        _("cancellation commission (percent of goods total)"), default=20, validators=PERCENT_VALIDATORS
    )
    return_commission_percent = models.PositiveSmallIntegerField(
        _("return commission for a customer mistake, %"), default=20, validators=PERCENT_VALIDATORS
    )
    class ReturnCommissionBase(models.TextChoices):
        GOODS_TOTAL = "goods_total", _("total goods amount of the order")
        ITEM = "item", _("price of the returned part")

    return_commission_base = models.CharField(
        _("return commission is calculated from"),
        max_length=16,
        choices=ReturnCommissionBase.choices,
        default=ReturnCommissionBase.GOODS_TOTAL,
        help_text=_(
            "Total goods amount: the commission percent is taken from the order's goods total (without delivery) "
            "and is withheld only once per order, even if parts are returned in several requests. "
            "Price of the returned part: the percent is taken from the returned part's price."
        ),
    )
    manager_error_return_commission_percent = models.PositiveSmallIntegerField(
        _("return commission for a manager mistake, %"),
        default=0,
        validators=PERCENT_VALIDATORS,
        help_text=_("Owner's decision: when the manager made a mistake the money is fully refunded (0%)."),
    )
    refund_shipping_on_defect = models.BooleanField(
        _("refund shipping for a defective part or a manager mistake"),
        default=True,
        help_text=_(
            "On: for a defective part or a manager mistake the customer gets back the part price and its share of "
            "the shipping price. For a customer's mistake shipping is never refunded."
        ),
    )
    return_period_days = models.PositiveSmallIntegerField(_("return period, days"), default=3)
    return_period_business_days = models.BooleanField(
        _("return period is counted in business days"),
        default=False,
        help_text=_("Owner's decision: calendar days. Off = calendar days."),
    )

    # Muddat
    lead_time_min_days = models.PositiveSmallIntegerField(_("lead time from, business days"), default=5)
    lead_time_max_days = models.PositiveSmallIntegerField(_("lead time to, business days"), default=21)
    stock_lead_time_min_days = models.PositiveSmallIntegerField(
        _("parts in stock: from, business days"), default=1,
        help_text=_("How soon a part from our warehouse is handed over or sent after the advance payment."),
    )
    stock_lead_time_max_days = models.PositiveSmallIntegerField(_("parts in stock: to, business days"), default=3)
    saturday_is_workday = models.BooleanField(
        _("Saturday is a business day"),
        default=False,
        help_text=_("Owner's decision: Saturday is not a business day. Off = only Monday–Friday are business days."),
    )

    # Narx
    default_markup_percent = models.DecimalField(
        _("default markup, %"),
        max_digits=6,
        decimal_places=2,
        default=0,
        help_text=_("Used when no price rule matches. 0 means the markup is not configured yet."),
    )
    price_rounding = models.PositiveIntegerField(
        _("round sale prices up to, so'm"), default=1000
    )
    quote_valid_days = models.PositiveSmallIntegerField(_("price offer is valid, days"), default=7)

    # Shaxsiy ma'lumotlar
    photo_retention_days = models.PositiveSmallIntegerField(
        _("customer photos are deleted after, days"),
        default=30,
        help_text=_("Counted from the day the request or order was closed."),
    )

    # Aloqa
    contact_phone = models.CharField(_("contact phone"), max_length=32, blank=True)
    telegram_username = models.CharField(
        _("Telegram username for customers"), max_length=64, blank=True,
        help_text=_("Without @. Used for the 'Write in Telegram' button."),
    )
    instagram_username = models.CharField(_("Instagram username"), max_length=64, blank=True)
    working_hours = models.CharField(_("working hours"), max_length=200, blank=True)
    payment_instructions = models.TextField(
        _("advance payment instructions"),
        blank=True,
        help_text=_("Shown to the customer after an order is created: card number, recipient, cash option."),
    )
    # Statik QR orqali to'lov: mijoz chek (skrinshot) yuklashi shartmi
    payment_receipt_required = models.BooleanField(
        _("require a receipt screenshot for QR payments"),
        default=True,
        help_text=_(
            "On: the customer must attach a screenshot of the payment receipt when reporting a QR payment. "
            "The manager confirms the payment after checking the receipt."
        ),
    )

    # Xabarlar va tashqi xizmatlar
    sms_notifications_enabled = models.BooleanField(
        _("send status SMS to customers without Telegram"), default=False
    )
    auto_currency_rates = models.BooleanField(
        _("update currency rates from the Central Bank automatically"),
        default=False,
        help_text=_("Open question: the rate source is not agreed yet. Off = the manager enters rates."),
    )

    # Avtomatik eslatmalar (apps.notifications.reminders)
    reminders_enabled = models.BooleanField(
        _("send automatic reminders"), default=True,
        help_text=_("Telegram reminders to managers and customers. Off = no reminders at all."),
    )
    reminder_from_hour = models.PositiveSmallIntegerField(
        _("send reminders from, hour"), default=9, validators=[MaxValueValidator(23)],
        help_text=_("Reminders are sent only between these hours (Tashkent time)."),
    )
    reminder_to_hour = models.PositiveSmallIntegerField(
        _("send reminders until, hour"), default=20, validators=[MaxValueValidator(24)]
    )
    reminder_new_minutes = models.PositiveSmallIntegerField(
        _("remind managers after, minutes"), default=30,
        help_text=_("New requests, orders to confirm and payments to check that nobody has handled. 0 = off."),
    )
    reminder_review_hours = models.PositiveSmallIntegerField(
        _("remind about requests under review after, hours"), default=4,
        help_text=_("The request is being reviewed, but prices have not been sent. 0 = off."),
    )
    reminder_repeat_hours = models.PositiveSmallIntegerField(
        _("repeat the reminder every, hours"), default=3,
        help_text=_("At most 3 reminders about one item. 0 = remind once."),
    )
    reminder_quote_days = models.PositiveSmallIntegerField(
        _("remind the customer about the prices after, days"), default=2,
        help_text=_("One message if the customer has not answered after the prices were sent. 0 = off."),
    )
    reminder_expiry_enabled = models.BooleanField(
        _("tell the customer one day before the prices expire"), default=True
    )

    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        verbose_name = _("business settings")
        verbose_name_plural = _("business settings")

    def __str__(self):
        return str(_("Business settings"))

    def clean(self):
        """Qiymatlarning o'zaro mosligi (admin shaklida tekshiriladi)."""
        super().clean()
        errors = {}
        if self.advance_threshold is not None and self.advance_threshold < 0:
            errors["advance_threshold"] = _("The threshold cannot be negative.")
        if (
            self.advance_percent_low is not None and self.advance_percent_high is not None
            and self.advance_percent_low > self.advance_percent_high
        ):
            errors["advance_percent_high"] = _(
                "The percent above the threshold must not be less than the percent up to the threshold."
            )
        if (
            self.lead_time_min_days is not None and self.lead_time_max_days is not None
            and self.lead_time_min_days > self.lead_time_max_days
        ):
            errors["lead_time_max_days"] = _("“To” must not be less than “from”.")
        if (
            self.stock_lead_time_min_days is not None and self.stock_lead_time_max_days is not None
            and self.stock_lead_time_min_days > self.stock_lead_time_max_days
        ):
            errors["stock_lead_time_max_days"] = _("“To” must not be less than “from”.")
        if self.default_markup_percent is not None and self.default_markup_percent < 0:
            errors["default_markup_percent"] = _("The markup cannot be negative.")
        if (
            self.reminder_from_hour is not None and self.reminder_to_hour is not None
            and self.reminder_from_hour >= self.reminder_to_hour
        ):
            errors["reminder_to_hour"] = _("The end hour must be later than the start hour.")
        if self.price_rounding is not None and self.price_rounding < 1:
            errors["price_rounding"] = _("Enter a value of at least 1.")
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.pk = 1
        self.telegram_username = clean_social_username(self.telegram_username)
        self.instagram_username = clean_social_username(self.instagram_username)
        super().save(*args, **kwargs)
        cache.delete(self.CACHE_KEY)

    def delete(self, *args, **kwargs):  # yagona yozuv o'chirilmaydi
        return (0, {})

    @classmethod
    def get(cls) -> "BusinessSettings":
        obj = cache.get(cls.CACHE_KEY)
        if obj is None:
            obj, _created = cls.objects.get_or_create(pk=1)
            cache.set(cls.CACHE_KEY, obj, 300)
        return obj


class Holiday(models.Model):
    """Bayram (dam olish) kunlari — olib kelish muddati hisobidan chiqariladi."""

    date = models.DateField(_("date"), unique=True)
    name = models.CharField(_("name"), max_length=200)

    class Meta:
        ordering = ["date"]
        verbose_name = _("holiday")
        verbose_name_plural = _("holidays")

    def __str__(self):
        return f"{self.date.isoformat()} — {self.name}"


class Region(models.Model):
    """Viloyatlar (yetkazish hududi)."""

    name = models.CharField(_("name"), max_length=100)
    sort_order = models.PositiveSmallIntegerField(_("sort order"), default=0)
    is_active = models.BooleanField(_("delivery available"), default=True)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name = _("region")
        verbose_name_plural = _("regions")

    def __str__(self):
        return self.name


class Counter(models.Model):
    """Yil bo'yicha ketma-ket raqamlar (Z-2026-000123)."""

    prefix = models.CharField(_("prefix"), max_length=8)
    year = models.PositiveSmallIntegerField(_("year"))
    value = models.PositiveIntegerField(_("last number"), default=0)

    class Meta:
        verbose_name = _("number counter")
        verbose_name_plural = _("number counters")
        constraints = [models.UniqueConstraint(fields=["prefix", "year"], name="uniq_counter_prefix_year")]

    @classmethod
    def next_number(cls, prefix: str) -> str:
        year = timezone.localdate().year
        # Yangi yilning birinchi raqamida parallel so'rovlar to'qnashsa — qayta urinamiz
        for attempt in range(3):
            try:
                with transaction.atomic():
                    counter, _created = cls.objects.select_for_update().get_or_create(
                        prefix=prefix, year=year
                    )
                    counter.value += 1
                    counter.save(update_fields=["value"])
                return f"{prefix}-{year}-{counter.value:06d}"
            except IntegrityError:
                if attempt == 2:
                    raise
        raise RuntimeError("unreachable")
