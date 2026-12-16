"""Sayt so'rov shakli (VIN so'rov ustasi) va variant tanlash shakli."""

from django import forms
from django.core.validators import FileExtensionValidator, MaxValueValidator
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import Region
from apps.core.utils import is_valid_vin, normalize_phone, normalize_vin, validate_image_size
from apps.customers.forms import setup_model_field
from apps.customers.models import Customer
from apps.orders.models import Order
from apps.vehicles.models import Make, VehicleModel, VehicleType

from .models import Inquiry

# HEIC/HEIF ro'yxatda yo'q: Pillow ularni pillow-heif kutubxonasisiz o'qiy olmaydi.
# iPhone `accept` dagi turlarni ko'rib, rasmni o'zi JPEG ga aylantirib yuboradi.
IMAGE_EXTENSIONS = ["jpg", "jpeg", "png", "webp"]
IMAGE_ACCEPT = "image/jpeg,image/png,image/webp"
IMAGE_FORMAT_ERROR = _("Upload a photo in JPG, PNG or WEBP format.")


class PhotoField(forms.ImageField):
    """Rasm maydoni: Django ning ~80 kengaytmali standart xabari o'rniga bitta qisqa xabar."""

    default_validators = []
    default_error_messages = {"invalid_image": IMAGE_FORMAT_ERROR}


def image_field(label):
    return PhotoField(
        label=label,
        required=False,
        validators=[validate_image_size, FileExtensionValidator(IMAGE_EXTENSIONS, message=IMAGE_FORMAT_ERROR)],
        widget=forms.ClearableFileInput(attrs={"accept": IMAGE_ACCEPT}),
    )


class InquiryForm(forms.Form):
    # 1-qadam: avtomobil
    vin = forms.CharField(
        label=_("VIN or frame number"),
        max_length=20,
        required=False,
        widget=forms.TextInput(
            attrs={"autocomplete": "off", "autocapitalize": "characters", "spellcheck": "false",
                   "placeholder": "JTMHV05J604123456"}
        ),
    )
    vehicle_type = forms.ModelChoiceField(
        label=_("Vehicle type"), queryset=VehicleType.objects.all(), required=False, empty_label=_("— any —")
    )
    make = forms.ModelChoiceField(
        label=_("Make"), queryset=Make.objects.filter(is_active=True), required=False, empty_label=_("— choose —")
    )
    model = forms.ModelChoiceField(
        label=_("Model"),
        queryset=VehicleModel.objects.filter(is_active=True).select_related("make"),
        required=False,
        empty_label=_("— choose —"),
    )
    year = forms.IntegerField(
        label=_("Year"), required=False, min_value=1950,
        widget=forms.NumberInput(attrs={"inputmode": "numeric", "placeholder": "2015"}),
    )
    engine = forms.CharField(
        label=_("Engine"), max_length=100, required=False,
        widget=forms.TextInput(attrs={"placeholder": _("e.g. 1GR-FE 4.0 petrol")}),
    )
    vehicle_text = forms.CharField(
        label=_("Make and model, if not in the list"), max_length=200, required=False,
        widget=forms.TextInput(attrs={"placeholder": _("e.g. Hino 500, 2012")}),
    )
    registration_photo = image_field(_("Photo of the vehicle registration certificate"))
    save_to_garage = forms.BooleanField(label=_("Save this vehicle to my garage"), required=False)

    # 3-qadam: aloqa
    customer_name = forms.CharField(
        label=_("Your name"), max_length=150, required=False, widget=forms.TextInput(attrs={"autocomplete": "name"})
    )
    phone = forms.CharField(
        label=_("Phone"),
        max_length=32,
        widget=forms.TextInput(
            attrs={"type": "tel", "autocomplete": "tel", "inputmode": "tel", "placeholder": "+998 90 123 45 67"}
        ),
    )
    region = forms.ModelChoiceField(
        label=_("Region"), queryset=Region.objects.filter(is_active=True), empty_label=_("— choose —")
    )
    contact_method = forms.ChoiceField(
        label=_("How should we contact you?"),
        choices=Inquiry.ContactMethod.choices,
        initial=Inquiry.ContactMethod.CALL,
        widget=forms.RadioSelect,
    )
    customer_type = forms.ChoiceField(
        label=_("You are"), choices=Customer.Type.choices, initial=Customer.Type.DRIVER, widget=forms.RadioSelect
    )
    workshop_name = forms.CharField(label=_("Workshop name"), max_length=150, required=False)
    comment = forms.CharField(
        label=_("Comment for the manager"), required=False, max_length=2000,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

    # 4-qadam: tasdiqlash
    consent = forms.BooleanField(label=_("I agree to the processing of my personal data"), required=True)

    # Spam tuzog'i (honeypot): odam ko'rmaydi, bot to'ldiradi
    website = forms.CharField(required=False, label="Website")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        max_year = timezone.localdate().year + 1
        self.fields["year"].validators.append(MaxValueValidator(max_year))
        self.fields["year"].widget.attrs["max"] = max_year
        self.fields["consent"].error_messages["required"] = _(
            "Please confirm that you agree to the processing of your personal data."
        )
        self.fields["phone"].error_messages["required"] = _("Enter your phone number.")
        self.fields["region"].error_messages["required"] = _("Choose your region.")
        # HTMX: transport turi → markalar, marka → modellar
        self.fields["vehicle_type"].widget.attrs.update(
            {"hx-get": reverse("customers:makes_options"), "hx-target": "#id_make", "hx-trigger": "change",
             "hx-include": "#id_make"}
        )
        self.fields["make"].widget.attrs.update(
            {"hx-get": reverse("customers:models_options"), "hx-target": "#id_model", "hx-trigger": "change",
             "hx-include": "#id_vehicle_type"}
        )
        # Tanlangan marka bo'yicha modellar ro'yxati; marka tanlanmagan bo'lsa — barcha modellar
        # markalar bo'yicha guruhlangan (JS ishlamasa ham model tanlash mumkin)
        make_id = self.data.get("make") if self.is_bound else (self.initial.get("make") or None)
        setup_model_field(self, make_id)

    def clean_vin(self):
        vin = normalize_vin(self.cleaned_data.get("vin"))
        if vin and not is_valid_vin(vin):
            raise forms.ValidationError(
                _("Check the VIN: 5–20 Latin letters and digits (a frame number may contain a hyphen).")
            )
        return vin

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data.get("phone"))
        if not phone:
            raise forms.ValidationError(_("Enter a valid phone number, for example +998 90 123 45 67."))
        return phone

    def clean(self):
        data = super().clean()
        if data.get("website"):
            # Honeypot to'ldirilgan (bot yoki brauzer avtoto'ldirishi) — umumiy xabar, maydon nomi aytilmaydi
            raise forms.ValidationError(_("The request could not be sent. Please try again."), code="spam")
        make = data.get("make")
        model = data.get("model")
        if model and make and model.make_id != make.pk:
            self.add_error("model", _("This model does not belong to the chosen make."))
        if model and not make:
            data["make"] = model.make
        if not (data.get("vin") or model or (data.get("vehicle_text") or "").strip()):
            if "vin" not in self.errors:
                raise forms.ValidationError(
                    _("Enter the VIN (or frame number), or choose the make and model, or write the vehicle in text."),
                    code="vehicle_required",
                )
        if data.get("customer_type") == Customer.Type.WORKSHOP and not (data.get("workshop_name") or "").strip():
            self.add_error("workshop_name", _("Enter the workshop name."))
        return data


class InquiryItemForm(forms.Form):
    name = forms.CharField(
        label=_("Part name"), max_length=255,
        widget=forms.TextInput(attrs={"placeholder": _("e.g. front shock absorber")}),
    )
    part_number = forms.CharField(
        label=_("Part number (if known)"), max_length=64, required=False,
        widget=forms.TextInput(attrs={"autocomplete": "off", "spellcheck": "false"}),
    )
    quantity = forms.IntegerField(
        label=_("Quantity"), min_value=1, max_value=100, initial=1,
        widget=forms.NumberInput(attrs={"inputmode": "numeric"}),
    )
    note = forms.CharField(label=_("Comment"), max_length=500, required=False)
    photo = image_field(_("Photo of the old part"))


class BaseItemFormSet(forms.BaseFormSet):
    default_error_messages = {
        "too_few_forms": _("Add at least one part."),
        "too_many_forms": _("You can add at most %(num)d parts to one request."),
    }

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        filled = [f for f in self.forms if f.cleaned_data and f.cleaned_data.get("name")]
        if not filled:
            raise forms.ValidationError(_("Add at least one part."))


InquiryItemFormSet = forms.formset_factory(
    InquiryItemForm, formset=BaseItemFormSet, extra=0, min_num=1, validate_min=True, max_num=20, validate_max=True
)


class ChooseDeliveryForm(forms.Form):
    """Variant tanlashda yetkazish ma'lumotlari."""

    delivery_method = forms.ChoiceField(
        label=_("Delivery"), choices=Order.DeliveryMethod.choices, initial=Order.DeliveryMethod.TAXI,
        widget=forms.RadioSelect,
    )
    region = forms.ModelChoiceField(
        label=_("Region"), queryset=Region.objects.filter(is_active=True), required=False, empty_label=_("— choose —")
    )
    city = forms.CharField(label=_("District / city"), max_length=100, required=False)
    address = forms.CharField(label=_("Address"), max_length=255, required=False)
    comment = forms.CharField(
        label=_("Comment"), max_length=500, required=False, widget=forms.Textarea(attrs={"rows": 2})
    )
    # Buyurtmada ham shaxsiy ma'lumot (manzil) yig'iladi — rozilik va oferta bilan tanishganlik tasdig'i
    consent = forms.BooleanField(
        label=_("I agree to the public offer and to the processing of my personal data"), required=True
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["consent"].error_messages["required"] = _(
            "Please confirm that you agree to the public offer and to the processing of your personal data."
        )

    def clean(self):
        data = super().clean()
        if data.get("delivery_method") != Order.DeliveryMethod.PICKUP and not data.get("region"):
            self.add_error("region", _("Choose the region for delivery."))
        return data
