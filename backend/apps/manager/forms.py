"""Menejer paneli shakllari. Telefon ekrani uchun: maydonlar kam, katta, kerakli klaviatura turi bilan."""

import re
from decimal import Decimal

from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import Holiday, Region
from apps.core.utils import is_valid_vin, normalize_phone, normalize_vin
from apps.inquiries.models import Channel, Inquiry, Quote
from apps.orders.models import Order, Payment, ReturnRequest, Shipment
from apps.suppliers.models import Currency, CurrencyRate, Supplier

from .permissions import is_panel_user

# Raqamli maydonlar telefonda raqamli klaviatura ochishi uchun
NUM = {"inputmode": "numeric", "autocomplete": "off"}
DEC = {"inputmode": "decimal", "autocomplete": "off"}


class DateInput(forms.DateInput):
    input_type = "date"

    def __init__(self, attrs=None):
        super().__init__(attrs=attrs, format="%Y-%m-%d")


# --- Sonlarni normallashtirish ------------------------------------------------------------
# Rus/o'zbek klaviaturalarida o'nlik belgisi — vergul; summalar ko'pincha bo'shliq bilan yoziladi ("1 000 000").

_NUMBER_SPACES = re.compile(r"[\s\u00a0\u202f\u2009'’_]+")
_THOUSANDS_COMMA = re.compile(r"-?\d{1,3}(?:,\d{3})+")
_THOUSANDS_DOT = re.compile(r"-?\d{1,3}(?:\.\d{3})+")


def normalize_number(value, integer: bool = False):
    """"1 000 000" → "1000000", "12700,50" → "12700.50", "1.234,5" → "1234.5", "1,234.5" → "1234.5".
    Butun son maydonida "1,000" / "1.000" — minglik ajratgich deb olinadi."""
    if value is None or not isinstance(value, str):
        return value
    text = _NUMBER_SPACES.sub("", value)
    if "," in text and "." in text:
        # Oxirgi uchragan belgi — o'nlik ajratgich, ikkinchisi — minglik
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        if text.count(",") > 1 or (integer and _THOUSANDS_COMMA.fullmatch(text)):
            text = text.replace(",", "")
        else:
            text = text.replace(",", ".")
    elif integer and _THOUSANDS_DOT.fullmatch(text):
        text = text.replace(".", "")
    return text


class MoneyField(forms.IntegerField):
    """So'mdagi butun summa: bo'shliq va minglik ajratgichlar qabul qilinadi."""

    def to_python(self, value):
        return super().to_python(normalize_number(value, integer=True))


class DecimalInputField(forms.DecimalField):
    """O'nlik son: vergul ham, nuqta ham o'nlik ajratgich sifatida qabul qilinadi."""

    def to_python(self, value):
        return super().to_python(normalize_number(value))


def not_in_future(value):
    if value and value > timezone.localdate():
        raise forms.ValidationError(_("The date cannot be in the future."))
    return value


# --- Kirish --------------------------------------------------------------------------


class StaffLoginForm(AuthenticationForm):
    """Faqat xodimlar (is_staff) kira oladi."""

    error_messages = {
        **AuthenticationForm.error_messages,
        "not_staff": _("This account has no access to the manager panel."),
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update({"autocapitalize": "none", "autocomplete": "username"})
        self.fields["password"].widget.attrs.update({"autocomplete": "current-password"})

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not is_panel_user(user):
            raise forms.ValidationError(self.error_messages["not_staff"], code="not_staff")


# --- Tez qo'shish -------------------------------------------------------------------------

# Soni faqat aniq yozilgan bo'lsa olinadi (qator yoki "|" dan oldingi qism oxirida):
#   "Moy filtri × 2", "Moy filtri *2", "Moy filtri, x2", "Moy filtri - x2", "Amortizator 2 ta", "Svecha 4 dona".
# Lotin "x" faqat oldida vergul/chiziqcha bo'lsa — "Kolodka bmw x5", "Bolt M8 x 20" — model/o'lcham, son emas.
_QTY_PATTERNS = (
    re.compile(r"^(?P<name>.+?)\s*[×*]\s*(?P<q>\d{1,3})$"),
    re.compile(r"^(?P<name>.+?)\s*[,;\-–—]\s*[xXхХ]\s*(?P<q>\d{1,3})$"),
    re.compile(r"^(?P<name>.+?)[\s,;\-–—]+(?P<q>\d{1,3})\s*(?i:ta|dona|шт|pcs|pc)\.?$"),
)
# "|" dan keyingi qism raqam — unda bo'shliq + "x3" model nomi bo'lishi mumkin emas, son deb olinadi
_QTY_AFTER_NUMBER = re.compile(r"^(?P<name>.+?)\s+[xXхХ]\s*(?P<q>\d{1,3})$")
_NAME_TRAILING = " ,;-–—"


def _split_quantity(text: str, part_number: bool = False) -> tuple[str, int | None]:
    text = text.strip()
    patterns = _QTY_PATTERNS + ((_QTY_AFTER_NUMBER,) if part_number else ())
    for pattern in patterns:
        match = pattern.match(text)
        if match:
            name = match.group("name").strip().rstrip(_NAME_TRAILING).strip()
            if name:
                return name, int(match.group("q"))
    return text, None


def parse_parts(text: str) -> list[dict]:
    """Har bir qator — bitta qism. Oxirida "× 2" (yoki *2, "2 ta", "2 dona") bo'lsa — soni.
    "nomi | raqami" ko'rinishida yozilsa, raqam alohida olinadi (son "|" dan oldin ham, keyin ham yozilishi mumkin)."""
    items = []
    for raw in (text or "").splitlines():
        line = raw.strip().lstrip("-•*").strip()
        if not line:
            continue
        part_number = ""
        if "|" in line:
            line, part_number = (x.strip() for x in line.split("|", 1))
        line, quantity = _split_quantity(line)
        if quantity is None and part_number:
            part_number, quantity = _split_quantity(part_number, part_number=True)
        if not line:
            continue
        quantity = quantity or 1
        items.append({"name": line[:255], "part_number": part_number[:64], "quantity": max(1, min(quantity, 999))})
    return items


# Foydalanuvchi nomlari: Instagram — harf, raqam, nuqta, pastki chiziq (30 gacha); Telegram — 5–32, nuqtasiz
_INSTAGRAM_USERNAME = re.compile(r"^[A-Za-z0-9._]{1,30}$")
_TELEGRAM_USERNAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{4,31}$")


class QuickAddForm(forms.Form):
    channel = forms.ChoiceField(
        label=_("Channel"),
        choices=[(Channel.PHONE, Channel.PHONE.label), (Channel.INSTAGRAM, Channel.INSTAGRAM.label),
                 (Channel.TELEGRAM, Channel.TELEGRAM.label), (Channel.SITE, Channel.SITE.label)],
        initial=Channel.PHONE,
        widget=forms.RadioSelect,
    )
    phone = forms.CharField(
        label=_("Phone"), required=False, max_length=32,
        widget=forms.TextInput(attrs={"inputmode": "tel", "placeholder": "+998 90 123 45 67", "autocomplete": "off"}),
    )
    username = forms.CharField(
        label=_("Instagram / Telegram username"), required=False, max_length=64,
        widget=forms.TextInput(attrs={"autocapitalize": "none", "placeholder": "@username", "autocomplete": "off"}),
    )
    name = forms.CharField(label=_("Name"), required=False, max_length=150)
    region = forms.ModelChoiceField(
        label=_("Region"), queryset=Region.objects.filter(is_active=True), required=False,
        empty_label=_("— not specified —"),
    )
    vin = forms.CharField(
        label=_("VIN or frame number"), required=False, max_length=30,
        widget=forms.TextInput(attrs={"autocapitalize": "characters", "autocomplete": "off"}),
    )
    vehicle_text = forms.CharField(
        label=_("Vehicle"), required=False, max_length=200,
        widget=forms.TextInput(attrs={"placeholder": _("e.g. Toyota Camry 2018 2.5")}),
    )
    parts = forms.CharField(
        label=_("Parts (one per line)"),
        widget=forms.Textarea(attrs={"rows": 4, "placeholder": _("Oil filter × 2\nFront shock absorber")}),
        help_text=_("Add “× 2” at the end of a line for quantity, “| number” for a part number."),
    )
    comment = forms.CharField(label=_("Comment"), required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def clean_phone(self):
        value = self.cleaned_data["phone"].strip()
        if not value:
            return ""
        phone = normalize_phone(value)
        if not phone:
            raise forms.ValidationError(_("Enter a valid phone number."))
        return phone

    def clean_username(self):
        value = self.cleaned_data["username"].strip()
        # Profil havolasi yozilgan bo'lsa — nomi olinadi
        value = re.sub(r"^(?:https?://)?(?:www\.)?(?:instagram\.com|t\.me|telegram\.me)/", "", value, flags=re.I)
        return value.strip().strip("/").lstrip("@").strip()

    def clean_vin(self):
        vin = normalize_vin(self.cleaned_data["vin"])
        if vin and not is_valid_vin(vin):
            raise forms.ValidationError(_("Enter a valid VIN or frame number."))
        return vin

    def clean_parts(self):
        items = parse_parts(self.cleaned_data["parts"])
        if not items:
            raise forms.ValidationError(_("Add at least one part."))
        return items

    def clean(self):
        data = super().clean()
        channel = data.get("channel")
        if not data.get("phone") and not data.get("username"):
            raise forms.ValidationError(_("Enter a phone number or a username."))
        if not data.get("phone") and channel not in (Channel.INSTAGRAM, Channel.TELEGRAM):
            self.add_error("phone", _("A phone number is required for this channel."))
        username = data.get("username")
        if username:
            pattern = _TELEGRAM_USERNAME if channel == Channel.TELEGRAM else _INSTAGRAM_USERNAME
            if not pattern.match(username):
                self.add_error("username", _("Enter a valid username: Latin letters, digits, “_” and “.”."))
        return data


# --- So'rov amallari ------------------------------------------------------------------------


class InquiryStatusForm(forms.Form):
    STATUSES = [
        Inquiry.Status.IN_REVIEW, Inquiry.Status.NEEDS_INFO, Inquiry.Status.NOT_FOUND, Inquiry.Status.REJECTED,
        Inquiry.Status.NEW,
    ]
    status = forms.ChoiceField(choices=[(s.value, s.label) for s in STATUSES])
    message = forms.CharField(required=False, max_length=2000)
    reason = forms.ChoiceField(choices=[("", "")] + list(Inquiry.RejectReason.choices), required=False)

    def clean(self):
        data = super().clean()
        if data.get("status") == Inquiry.Status.NEEDS_INFO and not (data.get("message") or "").strip():
            self.add_error("message", _("Write what the customer should clarify."))
        return data


class ItemQuantityForm(forms.Form):
    quantity = forms.IntegerField(label=_("Quantity"), min_value=1, max_value=999, widget=forms.TextInput(attrs=NUM))
    # Narxlar mijozga yuborilgan bo'lsa — son faqat shu belgi bilan o'zgaradi (variantlar qayta yuboriladi)
    confirm_resend = forms.BooleanField(label=_("Send the updated prices to the customer again"), required=False)


class NoteForm(forms.Form):
    manager_note = forms.CharField(
        label=_("Internal note"), required=False, widget=forms.Textarea(attrs={"rows": 3})
    )


class QuoteForm(forms.ModelForm):
    """Variant shakli: "Qism" va "Olib kelish" guruhlari. Qism narxi va olib kelish narxi bo'sh qoldirilsa —
    avtomatik hisoblanadi (qism: tannarx × kurs + ustama; olib kelish narxi: xarajatga teng)."""

    PART_FIELDS = ("kind", "brand_name", "part_number", "supplier", "cost", "currency", "markup_percent", "sale_price")
    SHIPPING_FIELDS = (
        "shipping_method", "shipping_note", "lead_time_min", "lead_time_max", "weight_kg", "shipping_cost",
        "shipping_price",
    )

    sale_price = MoneyField(
        label=_("Part price (1 pc), so'm"), required=False, min_value=0,
        widget=forms.TextInput(attrs={**NUM, "placeholder": _("auto")}),
        help_text=_("Without shipping. Leave empty to use the calculated price."),
    )
    shipping_cost = MoneyField(
        label=_("Shipping cost (all pcs), so'm"), required=False, min_value=0,
        widget=forms.TextInput(attrs={**NUM, "placeholder": _("auto")}),
        help_text=_("Internal: what the cargo company charges. Empty — calculated from the weight, if entered."),
    )
    shipping_price = MoneyField(
        label=_("Shipping price for the customer (all pcs), so'm"), required=False, min_value=0,
        widget=forms.TextInput(attrs={**NUM, "placeholder": _("auto")}),
        help_text=_("Shown to the customer separately. Empty — equal to the shipping cost."),
    )

    class Meta:
        model = Quote
        fields = [
            "kind", "brand_name", "part_number", "supplier", "cost", "currency",
            "markup_percent", "sale_price", "shipping_method", "shipping_note", "weight_kg", "shipping_cost",
            "shipping_price", "lead_time_min", "lead_time_max", "valid_until", "note",
        ]
        field_classes = {"cost": DecimalInputField, "markup_percent": DecimalInputField, "weight_kg": DecimalInputField}
        widgets = {
            "kind": forms.RadioSelect,
            "shipping_method": forms.RadioSelect,
            "brand_name": forms.TextInput(attrs={"autocomplete": "off", "list": "brand-list"}),
            "part_number": forms.TextInput(attrs={"autocomplete": "off", "autocapitalize": "characters"}),
            "cost": forms.TextInput(attrs=DEC),
            "markup_percent": forms.TextInput(attrs=DEC),
            "weight_kg": forms.TextInput(attrs=DEC),
            "lead_time_min": forms.TextInput(attrs=NUM),
            "lead_time_max": forms.TextInput(attrs=NUM),
            "valid_until": DateInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["supplier"].queryset = Supplier.objects.filter(is_active=True)
        self.fields["supplier"].required = False
        self.fields["supplier"].empty_label = _("— not specified —")
        self.fields["cost"].min_value = 0
        self.fields["markup_percent"].required = False
        method = self.fields["shipping_method"]
        method.required = True
        method.choices = list(Quote.ShippingMethod.choices)
        method.widget.choices = method.choices
        method.error_messages["required"] = _("Choose the shipping method.")
        if self.instance.pk:
            # Saqlangan variantdagi ustama menejer tanlovi — yetkazib beruvchi almashsa ham JS uni almashtirmaydi
            self.fields["markup_percent"].widget.attrs["data-manual"] = "1"

    def part_fields(self):
        return [self[name] for name in self.PART_FIELDS]

    def shipping_fields(self):
        return [self[name] for name in self.SHIPPING_FIELDS]

    def clean_cost(self):
        cost = self.cleaned_data["cost"]
        if cost is None or cost <= 0:
            raise forms.ValidationError(_("Enter the cost price."))
        return cost

    def clean_markup_percent(self):
        value = self.cleaned_data.get("markup_percent")
        if value is not None and value < 0:
            raise forms.ValidationError(_("The markup cannot be negative."))
        return value

    def clean_weight_kg(self):
        value = self.cleaned_data.get("weight_kg")
        if value is not None and value <= 0:
            raise forms.ValidationError(_("Enter a value greater than zero."))
        return value

    def clean_valid_until(self):
        value = self.cleaned_data.get("valid_until")
        if value and value < timezone.localdate():
            raise forms.ValidationError(_("The date cannot be in the past."))
        return value

    def clean(self):
        data = super().clean()
        lo, hi = data.get("lead_time_min"), data.get("lead_time_max")
        if lo is not None and hi is not None and lo > hi:
            self.add_error("lead_time_max", _("“To” must not be less than “from”."))
        if data.get("shipping_method") == Quote.ShippingMethod.OTHER and not (data.get("shipping_note") or "").strip():
            self.add_error("shipping_note", _("Describe the shipping method."))
        return data


# --- Buyurtma amallari ------------------------------------------------------------------------


class TransitionForm(forms.Form):
    status = forms.ChoiceField(choices=Order.Status.choices)
    note = forms.CharField(required=False, max_length=500)


class PaymentForm(forms.ModelForm):
    allow_overpayment = forms.BooleanField(
        label=_("The customer really paid more than the balance due"), required=False
    )

    class Meta:
        model = Payment
        fields = ["kind", "method", "amount", "paid_at", "transaction_id", "fiscal_receipt", "note"]
        field_classes = {"amount": MoneyField}
        widgets = {
            "kind": forms.RadioSelect,
            "amount": forms.TextInput(attrs=NUM),
            "paid_at": DateInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Qaytarish to'lovi faqat bekor qilish / qaytarish orqali yoziladi
        self.fields["kind"].choices = [
            (Payment.Kind.ADVANCE, Payment.Kind.ADVANCE.label),
            (Payment.Kind.REMAINING, Payment.Kind.REMAINING.label),
        ]

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount is None or amount <= 0:
            raise forms.ValidationError(_("The amount must be greater than zero."))
        return amount

    def clean_paid_at(self):
        return not_in_future(self.cleaned_data.get("paid_at"))


class PaymentVoidForm(forms.Form):
    reason = forms.CharField(label=_("Reason"), max_length=150)


class ConfirmAdvanceForm(forms.Form):
    paid_on = forms.DateField(label=_("Advance received on"), required=False, widget=DateInput())
    allow_partial = forms.BooleanField(label=_("Confirm even if the advance is not paid in full"), required=False)

    def clean_paid_on(self):
        return not_in_future(self.cleaned_data.get("paid_on"))


class DeliveryFeeForm(forms.Form):
    delivery_fee = MoneyField(
        label=_("Delivery to the region, so'm"), min_value=0, widget=forms.TextInput(attrs=NUM)
    )


class ShipmentForm(forms.ModelForm):
    set_shipped = forms.BooleanField(label=_("Set status “Sent to the region” and notify the customer"), required=False)

    class Meta:
        model = Shipment
        fields = ["method", "carrier_name", "carrier_phone", "vehicle_plate", "sent_at", "note"]
        widgets = {
            "method": forms.RadioSelect,
            "carrier_phone": forms.TextInput(attrs={"inputmode": "tel"}),
            "vehicle_plate": forms.TextInput(attrs={"autocapitalize": "characters"}),
            "sent_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sent_at"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"]

    def clean_carrier_phone(self):
        value = self.cleaned_data["carrier_phone"].strip()
        return normalize_phone(value) or value


class CancellationForm(forms.Form):
    travel_costs = MoneyField(
        label=_("Travel costs, so'm"), min_value=0, required=False, initial=0, widget=forms.TextInput(attrs=NUM)
    )
    reason = forms.CharField(label=_("Reason"), max_length=255)
    initiated_by_customer = forms.BooleanField(label=_("The customer refused"), required=False, initial=True)

    def clean_travel_costs(self):
        return self.cleaned_data.get("travel_costs") or 0


class RefundForm(forms.Form):
    method = forms.ChoiceField(label=_("Refund method"), choices=Payment.Method.choices,
                               initial=Payment.Method.CARD_TRANSFER)


class ReturnDecideForm(forms.Form):
    decision = forms.ChoiceField(choices=[("approve", "approve"), ("reject", "reject")])
    reason = forms.ChoiceField(label=_("Reason"), choices=ReturnRequest.Reason.choices)
    note = forms.CharField(label=_("Comment"), required=False, max_length=500)


class CatalogItemForm(forms.Form):
    """Brendi yoki raqami yo'q buyurtma qatorini katalogga qo'shishda — menejer ularni kiritadi."""

    brand_name = forms.CharField(label=_("Brand"), required=False, max_length=100)
    part_number = forms.CharField(label=_("Part number"), required=False, max_length=64)


class ReturnCreateForm(forms.Form):
    item = forms.IntegerField(widget=forms.HiddenInput)
    quantity = forms.IntegerField(label=_("Quantity"), min_value=1, initial=1, widget=forms.TextInput(attrs=NUM))
    reason = forms.ChoiceField(label=_("Reason"), choices=ReturnRequest.Reason.choices)
    description = forms.CharField(label=_("Description"), required=False, widget=forms.Textarea(attrs={"rows": 2}))


# --- Bayramlar va kurslar ---------------------------------------------------------------------


class HolidayForm(forms.Form):
    date = forms.DateField(label=_("Date"), widget=DateInput())
    name = forms.CharField(label=_("Name (Uzbek, Latin)"), max_length=200)

    def clean_date(self):
        date = self.cleaned_data["date"]
        if Holiday.objects.filter(date=date).exists():
            raise forms.ValidationError(_("This date is already in the list."))
        return date


class RateForm(forms.Form):
    date = forms.DateField(label=_("Date"), widget=DateInput(), initial=timezone.localdate)
    currency = forms.ChoiceField(
        label=_("Currency"), choices=[c for c in Currency.choices if c[0] != Currency.UZS], initial=Currency.USD
    )
    rate = DecimalInputField(
        label=_("Rate, so'm for 1 unit"), max_digits=14, decimal_places=4, min_value=Decimal("0.0001"),
        widget=forms.TextInput(attrs=DEC),
    )

    def clean_date(self):
        return not_in_future(self.cleaned_data.get("date"))

    def save(self):
        data = self.cleaned_data
        obj, _created = CurrencyRate.objects.update_or_create(
            date=data["date"], currency=data["currency"],
            defaults={"rate": data["rate"], "source": CurrencyRate.Source.MANUAL},
        )
        return obj
