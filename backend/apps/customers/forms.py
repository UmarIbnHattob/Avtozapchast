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


def grouped_model_choices(empty_label):
    """Barcha faol modellar markalar bo'yicha guruhlangan (<optgroup>). Marka tanlanmagan shaklda JS ishlamasa
    ham model tanlash mumkin bo'lsin; JS/HTMX marka tanlanganda ro'yxatni toraytiradi."""
    groups: dict[str, list] = {}
    for m in VehicleModel.objects.filter(is_active=True, make__is_active=True).select_related("make").order_by(
        "make__name", "name"
    ):
        groups.setdefault(m.make.name, []).append((m.pk, m.name))
    return [("", empty_label), *groups.items()]


def setup_model_field(form, make_id):
    """Model maydoni: marka ma'lum bo'lsa — faqat shu marka modellari, aks holda hammasi guruhlangan."""
    field = form.fields["model"]
    if make_id and str(make_id).isdigit():
        field.queryset = VehicleModel.objects.filter(make_id=make_id, is_active=True)
    else:
        # Tanlov ro'yxati faqat ko'rinish uchun; tekshiruv querysetda (barcha faol modellar)
        field.choices = grouped_model_choices(field.empty_label)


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
        widget=forms.TextInput(attrs={
            "autocapitalize": "characters", "spellcheck": "false",
            # Mijoz tomonidagi tekshiruv (ui.js zapForm): bo'shliqlarsiz 5–20 lotin harf, raqam yoki "-" — clean_vin bilan bir xil
            "pattern": r"\s*([A-Za-z0-9\-]\s*){5,20}",
            "data-msg-invalid": _("Check the VIN: 5–20 Latin letters and digits (a frame number may contain a hyphen)."),
        }),
    )
    title = forms.CharField(
        label=_("Name (optional)"), max_length=150, required=False,
        widget=forms.TextInput(attrs={"placeholder": _("e.g. Dad's car")}),
    )

    def __init__(self, *args, allow_vin_only=False, **kwargs):
        super().__init__(*args, **kwargs)
        # Brauzer garajidan ko'chirishda faqat VIN bilan saqlangan avtomobil ham qabul qilinadi
        self.allow_vin_only = allow_vin_only
        if allow_vin_only:
            self.fields["make"].required = False
        self.fields["make"].widget.attrs.update(
            {"hx-get": reverse("customers:models_options"), "hx-target": "#id_model", "hx-trigger": "change",
             "hx-disabled-elt": "#id_model"}
        )
        make_id = self.data.get("make") if self.is_bound else self.initial.get("make")
        setup_model_field(self, make_id)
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
        if data.get("model") and not data.get("make"):
            data["make"] = data["model"].make
        if self.allow_vin_only and not data.get("make") and not data.get("vin") and "vin" not in self.errors:
            raise forms.ValidationError(_("Choose the make or enter the VIN."))
        return data
