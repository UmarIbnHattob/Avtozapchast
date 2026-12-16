"""Mijoz shakllari: telefon orqali kirish, profil, garaj."""

from django import forms
from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import Region
from apps.core.utils import is_valid_vin, normalize_phone, normalize_vin
from apps.vehicles.models import Make, VehicleModel

from .models import Customer


class PhoneForm(forms.Form):
    phone = forms.CharField(
        label=_("Phone"),
        max_length=32,
        widget=forms.TextInput(
            attrs={"type": "tel", "autocomplete": "tel", "inputmode": "tel", "placeholder": "+998 90 123 45 67"}
        ),
    )
    consent = forms.BooleanField(label=_("I agree to the processing of my personal data"), required=True)

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data.get("phone"))
        if not phone:
            raise forms.ValidationError(_("Enter a valid phone number, for example +998 90 123 45 67."))
        return phone


class CodeForm(forms.Form):
    code = forms.CharField(
        label=_("Code"),
        max_length=6,
        min_length=6,
        widget=forms.TextInput(
            attrs={"inputmode": "numeric", "autocomplete": "one-time-code", "pattern": "[0-9]{6}", "placeholder": "000000"}
        ),
    )

    def clean_code(self):
        code = (self.cleaned_data.get("code") or "").strip()
        if not code.isdigit():
            raise forms.ValidationError(_("The code consists of 6 digits."))
        return code


class ProfileForm(forms.ModelForm):
    language = forms.ChoiceField(label=_("Language of messages"), choices=settings.LANGUAGES)

    class Meta:
        model = Customer
        fields = ["name", "region", "city", "address", "customer_type", "workshop_name", "language"]
        widgets = {"customer_type": forms.RadioSelect}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["region"].queryset = Region.objects.filter(is_active=True)
        self.fields["region"].empty_label = _("— choose —")

    def clean(self):
        data = super().clean()
        if data.get("customer_type") == Customer.Type.WORKSHOP and not (data.get("workshop_name") or "").strip():
            self.add_error("workshop_name", _("Enter the workshop name."))
        return data


class GarageVehicleForm(forms.Form):
    make = forms.ModelChoiceField(
        label=_("Make"), queryset=Make.objects.filter(is_active=True), empty_label=_("— choose —")
    )
    model = forms.ModelChoiceField(
        label=_("Model"), queryset=VehicleModel.objects.filter(is_active=True), required=False,
        empty_label=_("— choose —"),
    )
    year = forms.IntegerField(
        label=_("Year"), required=False, min_value=1950,
        widget=forms.NumberInput(attrs={"inputmode": "numeric", "placeholder": "2015"}),
    )
    vin = forms.CharField(
        label=_("VIN or frame number"), max_length=20, required=False,
        widget=forms.TextInput(attrs={"autocapitalize": "characters", "spellcheck": "false"}),
    )
    title = forms.CharField(
        label=_("Name (optional)"), max_length=150, required=False,
        widget=forms.TextInput(attrs={"placeholder": _("e.g. Dad's car")}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["make"].widget.attrs.update(
            {"hx-get": reverse("customers:models_options"), "hx-target": "#id_model", "hx-trigger": "change"}
        )
        make_id = self.data.get("make") if self.is_bound else None
        if make_id and str(make_id).isdigit():
            self.fields["model"].queryset = VehicleModel.objects.filter(make_id=make_id, is_active=True)
        elif not self.is_bound:
            self.fields["model"].queryset = VehicleModel.objects.none()
        self.fields["year"].widget.attrs["max"] = timezone.localdate().year + 1

    def clean_year(self):
        year = self.cleaned_data.get("year")
        if year and year > timezone.localdate().year + 1:
            raise forms.ValidationError(_("Check the year."))
        return year

    def clean_vin(self):
        vin = normalize_vin(self.cleaned_data.get("vin"))
        if vin and not is_valid_vin(vin):
            raise forms.ValidationError(
                _("Check the VIN: 5–20 Latin letters and digits (a frame number may contain a hyphen).")
            )
        return vin

    def clean(self):
        data = super().clean()
        if data.get("model") and data.get("make") and data["model"].make_id != data["make"].pk:
            self.add_error("model", _("This model does not belong to the chosen make."))
        return data
