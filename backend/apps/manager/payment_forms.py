"""Menejer paneli: statik QR orqali to'lov — mijoz xabarini tasdiqlash / rad etish va QR kodlarni boshqarish."""

import re

from django import forms
from django.utils.translation import gettext_lazy as _

from apps.orders.models import PaymentQR

from .forms import NUM, MoneyField

_LANGUAGE_SUFFIX = {"uz": "O‘zbekcha", "uz_cyrl": "Ўзбекча", "ru": "Русский", "en": "English"}
_LANGS = ("uz", "uz_cyrl", "ru", "en")


class ClaimConfirmForm(forms.Form):
    amount = MoneyField(
        label=_("Amount received, so'm"), min_value=1, widget=forms.TextInput(attrs=NUM),
        help_text=_("Check the amount on the receipt and in the bank app."),
    )
    allow_overpayment = forms.BooleanField(
        label=_("The customer really paid more than the balance due"), required=False
    )
    confirm_advance = forms.BooleanField(
        label=_("Also confirm the advance payment if it is now paid in full"), required=False
    )


class ClaimRejectForm(forms.Form):
    reason = forms.CharField(
        label=_("Reason (the customer will see it)"), max_length=300,
        widget=forms.TextInput(attrs={"placeholder": _("For example: the money has not arrived")}),
    )


class PaymentQRForm(forms.ModelForm):
    class Meta:
        model = PaymentQR
        fields = (
            "provider", "title_uz", "title_uz_cyrl", "title_ru", "title_en", "image", "recipient_name",
            "card_number", "note_uz", "note_uz_cyrl", "note_ru", "note_en", "sort_order", "is_active",
        )
        widgets = {
            "provider": forms.RadioSelect,
            "image": forms.ClearableFileInput(attrs={"accept": "image/png,image/jpeg,image/webp,image/svg+xml"}),
            "sort_order": forms.TextInput(attrs=NUM),
            "card_number": forms.TextInput(attrs={"autocomplete": "off", "placeholder": "8600 **** **** 1234"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["title_uz"].required = True
        for prefix in ("title_", "note_"):
            for code in _LANGS:
                field = self.fields[prefix + code]
                label = re.sub(r"\s*\[[^\]]+\]$", "", str(field.label))  # modeltranslation "[uz]" qo'shimchasi
                field.label = f"{label} · {_LANGUAGE_SUFFIX[code]}"
                if code != "uz":
                    field.help_text = _("Leave empty to use the Uzbek text.")

    def save(self, commit=True):
        # Rasm almashtirilganda eski fayl o'chiriladi (ochiq media'da keraksiz QR qolmasin)
        old_name = ""
        if self.instance.pk and "image" in self.changed_data:
            old_name = PaymentQR.objects.filter(pk=self.instance.pk).values_list("image", flat=True).first() or ""
        obj = super().save(commit=commit)
        if commit and old_name and old_name != obj.image.name:
            obj.image.storage.delete(old_name)
        return obj
