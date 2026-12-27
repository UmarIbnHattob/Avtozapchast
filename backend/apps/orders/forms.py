"""Mijoz uchun shakllar: buyurtmani topish va qaytarish so'rovi."""

import re

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.core.utils import normalize_phone
from apps.inquiries.forms import image_field

from .models import ReturnRequest

# Rus/kirill klaviaturasida yozilgan, lotinga o'xshash harflar: "В-2026-…" → "B-2026-…", "З-…" → "Z-…"
_LOOKALIKES = str.maketrans({"В": "B", "в": "B", "З": "Z", "з": "Z"})
_NUMBER_RE = re.compile(r"^([BZ])?-?(\d{4})-?(\d{1,6})$")


def normalize_record_number(value: str) -> str:
    """Buyurtma/so'rov raqamini kanonik ko'rinishga keltiradi: "в 2026 5" → "B-2026-000005".
    Prefiks yo'q bo'lsa "-2026-000005" qaytadi (qidiruvda B va Z ikkalasi tekshiriladi)."""
    raw = re.sub(r"[\s_]+", "-", (value or "").strip().translate(_LOOKALIKES).upper())
    raw = re.sub(r"-+", "-", raw).strip("-")
    match = _NUMBER_RE.match(raw)
    if not match:
        return raw
    prefix, year, seq = match.groups()
    return f"{prefix or ''}-{year}-{int(seq):06d}"


class OrderLookupForm(forms.Form):
    number = forms.CharField(
        label=_("Order or request number"),
        max_length=20,
        widget=forms.TextInput(attrs={"placeholder": "B-2026-000123", "autocapitalize": "characters", "spellcheck": "false"}),
    )
    phone = forms.CharField(
        label=_("Phone"),
        max_length=32,
        widget=forms.TextInput(attrs={"type": "tel", "autocomplete": "tel", "inputmode": "tel", "placeholder": "+998 90 123 45 67"}),
    )

    def clean_number(self):
        return normalize_record_number(self.cleaned_data.get("number"))

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data.get("phone"))
        if not phone:
            raise forms.ValidationError(_("Enter a valid phone number, for example +998 90 123 45 67."))
        return phone


class ReturnRequestForm(forms.Form):
    # Mijoz faqat ikki sababdan birini tanlaydi; menejer xatosini menejer belgilaydi
    REASONS = [
        (ReturnRequest.Reason.DEFECT, _("The part is defective")),
        (ReturnRequest.Reason.CUSTOMER_ERROR, _("I ordered the wrong part (my mistake)")),
    ]

    item = forms.ChoiceField(label=_("Part"))
    quantity = forms.IntegerField(label=_("Quantity"), min_value=1, initial=1)
    reason = forms.ChoiceField(label=_("Reason"), choices=REASONS, widget=forms.RadioSelect)
    description = forms.CharField(
        label=_("Describe the problem"), max_length=2000, widget=forms.Textarea(attrs={"rows": 4})
    )
    photo = image_field(_("Photo"))
    # Qaytariladigan summa 0 bo'lsa (komissiya qism narxidan kam emas) mijoz buni alohida tasdiqlaydi
    accept_no_refund = forms.BooleanField(
        label=_("I understand that nothing will be refunded for this return"), required=False
    )

    def __init__(self, *args, items=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.items = {str(item.pk): item for item in items}
        self.fields["item"].choices = [
            (str(item.pk), f"{item.name} — {item.brand_name} {item.part_number}".strip(" —"))
            for item in items
        ]

    def clean(self):
        data = super().clean()
        item = self.items.get(data.get("item") or "")
        quantity = data.get("quantity")
        if item and quantity:
            available = item.quantity - item.returned_quantity
            if quantity > available:
                self.add_error("quantity", _("You can return at most %(n)s pcs.") % {"n": available})
        data["order_item"] = item
        return data


OTHER_APP = "other"

# Summa: raqamlar, minglik ajratgich faqat bo'shliq (oddiy, U+00A0, U+2009, U+202F); oxirida ixtiyoriy "so'm"
_AMOUNT_SPACES_RE = re.compile(r"[ \u00a0\u2009\u202f]+")
_AMOUNT_RE = re.compile(r"\d+(?:[ \u00a0\u2009\u202f]+\d+)*")
_AMOUNT_SUFFIX_RE = re.compile(r"\s*(?:so['‘’ʻ`]?m|сўм|сум|sum|uzs)\.?$", re.IGNORECASE)


def parse_amount(value) -> int:
    """Butun so'm: "1 500 000", "1500000", "1 500 000 so'm". Minglik ajratgich sifatida faqat bo'shliq
    (oddiy, ajralmas, ingichka) qabul qilinadi. Manfiy son, kasr ("1.5", "12,5"), nuqta / vergul va
    boshqa belgilar — xato (avval "-5" jimgina 5 so'mga, "1,5" esa 1 so'mga aylanib qolardi)."""
    raw = (value or "").strip()
    raw = _AMOUNT_SUFFIX_RE.sub("", raw).strip()
    if not _AMOUNT_RE.fullmatch(raw):
        raise forms.ValidationError(
            _("Enter the amount in so'm as a whole number, digits only, for example 1 500 000."),
            code="invalid",
        )
    digits = _AMOUNT_SPACES_RE.sub("", raw)
    if len(digits) > 13:
        raise forms.ValidationError(_("The amount is too large."), code="too_large")
    if int(digits) <= 0:
        raise forms.ValidationError(_("The amount must be greater than zero."), code="zero")
    return int(digits)


class PaymentClaimForm(forms.Form):
    """Mijoz: "To'ladim" — summa, ilova, chek skrinshoti (sozlamaga qarab majburiy), izoh."""

    amount = forms.CharField(
        label=_("Amount paid, so'm"),
        max_length=20,
        widget=forms.TextInput(attrs={
            "inputmode": "numeric", "autocomplete": "off", "placeholder": "1 500 000",
            # Mijoz tomonidagi tekshiruv (ui.js zapForm, novalidate): noldan katta son — clean_amount bilan bir xil
            "pattern": r".*[1-9].*", "data-msg-invalid": _("The amount must be greater than zero."),
        }),
    )
    app = forms.ChoiceField(label=_("Paid with"), widget=forms.RadioSelect)
    receipt = image_field(_("Receipt screenshot"))
    comment = forms.CharField(
        label=_("Comment"), max_length=300, required=False,
        widget=forms.TextInput(attrs={"placeholder": _("For example: paid from my wife's card")}),
    )

    def __init__(self, *args, qrs=(), receipt_required=True, **kwargs):
        super().__init__(*args, **kwargs)
        self.qrs = {str(qr.pk): qr for qr in qrs}
        self.fields["app"].choices = [(str(qr.pk), qr.title) for qr in qrs] + [(OTHER_APP, _("Other"))]
        if len(self.qrs) == 1:
            self.fields["app"].initial = next(iter(self.qrs))
        receipt = self.fields["receipt"]
        receipt.required = receipt_required
        if receipt_required:
            receipt.error_messages["required"] = _("Attach a screenshot of the payment receipt.")
        else:
            receipt.label = _("Receipt screenshot (optional)")

    def clean_amount(self):
        return parse_amount(self.cleaned_data.get("amount"))

    def clean_app(self):
        value = self.cleaned_data.get("app")
        return self.qrs.get(value)  # "Boshqa" → None
