"""Yetkazib beruvchilar, logistika, valyuta kurslari va narx qoidalari. Mijozga ko'rsatilmaydi."""

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Country(models.TextChoices):
    AE = "AE", _("UAE (Dubai)")
    CN = "CN", _("China")
    RU = "RU", _("Russia")
    KR = "KR", _("South Korea")
    JP = "JP", _("Japan")
    DE = "DE", _("Germany")
    TR = "TR", _("Turkey")
    US = "US", _("USA")
    KZ = "KZ", _("Kazakhstan")
    OTHER = "XX", _("Other country")


class Currency(models.TextChoices):
    USD = "USD", "USD"
    AED = "AED", "AED"
    CNY = "CNY", "CNY"
    RUB = "RUB", "RUB"
    EUR = "EUR", "EUR"
    KRW = "KRW", "KRW"
    JPY = "JPY", "JPY"
    UZS = "UZS", _("so'm")


class Supplier(models.Model):
    name = models.CharField(_("name"), max_length=150)
    country = models.CharField(_("country"), max_length=2, choices=Country.choices)
    currency = models.CharField(_("currency"), max_length=3, choices=Currency.choices, default=Currency.USD)
    lead_time_min = models.PositiveSmallIntegerField(_("usual lead time from, days"), null=True, blank=True)
    lead_time_max = models.PositiveSmallIntegerField(_("usual lead time to, days"), null=True, blank=True)
    contact = models.CharField(_("contact"), max_length=255, blank=True, help_text=_("Phone, WhatsApp, Telegram"))
    reliability = models.PositiveSmallIntegerField(
        _("reliability (1–5)"), null=True, blank=True, choices=[(i, str(i)) for i in range(1, 6)]
    )
    note = models.TextField(_("note"), blank=True)
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("supplier")
        verbose_name_plural = _("suppliers")

    def __str__(self):
        return f"{self.name} ({self.get_country_display()})" if self.country else self.name


class CountryLogistics(models.Model):
    """Ichki hisob uchun: davlatdan 1 kg yetkazish xarajati."""

    country = models.CharField(_("country"), max_length=2, choices=Country.choices, unique=True)
    cost_per_kg = models.DecimalField(_("delivery cost per 1 kg"), max_digits=12, decimal_places=2)
    currency = models.CharField(_("currency"), max_length=3, choices=Currency.choices, default=Currency.USD)
    note = models.CharField(_("note"), max_length=255, blank=True)

    class Meta:
        verbose_name = _("country logistics")
        verbose_name_plural = _("country logistics")

    def __str__(self):
        return f"{self.get_country_display()}: {self.cost_per_kg} {self.currency}/kg"


class CurrencyRate(models.Model):
    class Source(models.TextChoices):
        MANUAL = "manual", _("Entered manually")
        CBU = "cbu", _("Central Bank of Uzbekistan")

    date = models.DateField(_("date"))
    currency = models.CharField(_("currency"), max_length=3, choices=Currency.choices)
    rate = models.DecimalField(
        _("rate, so'm for 1 unit"), max_digits=14, decimal_places=4, validators=[MinValueValidator(Decimal("0.0001"))]
    )
    source = models.CharField(_("source"), max_length=8, choices=Source.choices, default=Source.MANUAL)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["-date", "currency"]
        verbose_name = _("currency rate")
        verbose_name_plural = _("currency rates")
        constraints = [models.UniqueConstraint(fields=["date", "currency"], name="uniq_rate_date_currency")]

    def __str__(self):
        return f"{self.date.isoformat()} {self.currency} = {self.rate}"

    @classmethod
    def latest_obj(cls, currency: str):
        """Valyutaning bugungacha (bugun ham kiradi) eng so'nggi kurs yozuvi. Kelajak sanali yozuv
        (xato yoki oldindan kiritilgan) o'z kuni kelmaguncha ishlatilmaydi."""
        return (
            cls.objects.filter(currency=currency, date__lte=timezone.localdate()).order_by("-date", "-id").first()
        )

    @classmethod
    def latest(cls, currency: str):
        """Valyutaning eng so'nggi kursi (so'm uchun — 1)."""
        if currency == Currency.UZS:
            return Decimal(1)
        obj = cls.latest_obj(currency)
        return obj.rate if obj else None


class PriceRule(models.Model):
    """Sotuv narxi qoidasi. Eng aniq qoida tanlanadi: davlat + kategoriya > kategoriya > davlat."""

    name = models.CharField(_("name"), max_length=150)
    country = models.CharField(_("country"), max_length=2, choices=Country.choices, blank=True)
    category = models.ForeignKey(
        "catalog.Category", verbose_name=_("category"), on_delete=models.CASCADE, null=True, blank=True
    )
    markup_percent = models.DecimalField(_("markup, %"), max_digits=6, decimal_places=2)
    min_profit = models.BigIntegerField(_("minimum profit per unit, so'm"), default=0)
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("price rule")
        verbose_name_plural = _("price rules")

    def __str__(self):
        return f"{self.name}: {self.markup_percent}%"

    @classmethod
    def match(cls, country: str = "", category_id=None):
        rules = list(cls.objects.filter(is_active=True))

        def score(rule):
            if rule.country and rule.country != country:
                return -1
            if rule.category_id and rule.category_id != category_id:
                return -1
            return (2 if rule.category_id else 0) + (1 if rule.country else 0)

        best = max(rules, key=score, default=None)
        if best is None or score(best) < 0:
            return None
        return best
