"""Mijoz uchun shakllar: buyurtmani topish va qaytarish so'rovi."""

from django import forms
from django.core.validators import FileExtensionValidator
from django.utils.translation import gettext_lazy as _

from apps.core.utils import normalize_phone, validate_image_size

from .models import ReturnRequest

IMAGE_EXTENSIONS = ["jpg", "jpeg", "png", "webp", "heic", "heif"]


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
        return (self.cleaned_data.get("number") or "").strip().upper().replace(" ", "")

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
    photo = forms.ImageField(
        label=_("Photo"),
        required=False,
        validators=[validate_image_size, FileExtensionValidator(IMAGE_EXTENSIONS)],
        widget=forms.ClearableFileInput(attrs={"accept": "image/*"}),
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
