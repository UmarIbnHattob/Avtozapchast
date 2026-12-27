"""Sayt so'rov shakli (bitta sahifa) va variant tanlash shakli."""

from django import forms
from django.core.validators import FileExtensionValidator
from django.utils.translation import gettext_lazy as _

from apps.core.models import Region
from apps.core.utils import normalize_phone, validate_image_size
from apps.orders.models import Order

from .parsing import parse_parts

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


MAX_PARTS = 20
# Mijoz tomonidagi tekshiruv (ui.js zapForm) — normalize_phone bilan bir xil: 9 raqam, 998 + 9 raqam yoki "+" bilan xalqaro
PHONE_PATTERN = r"\D*(\d\D*){9}|\D*9\D*9\D*8\D*(\d\D*){9}|\s*\+\D*(?!9\D*9\D*8)(\d\D*){10,15}"
PHONE_ERROR = _("Enter a valid phone number, for example +998 90 123 45 67.")
VEHICLE_ERROR = _(
    "Write the VIN or the make, model and year of the vehicle — or attach a photo of the registration certificate."
)
PARTS_ERROR = _("Write which part you need.")
CONSENT_ERROR = _("Please confirm that you agree to the processing of your personal data.")


class InquiryForm(forms.Form):
    """Bitta sahifalik so'rov: avtomobil, qism(lar), telefon. Qolgani ixtiyoriy.
    Avtomobil va qismlar erkin matnda yoziladi — VIN, marka, soni va raqamini apps.inquiries.parsing ajratadi."""

    vehicle = forms.CharField(
        label=_("VIN or make, model and year"),
        max_length=200,
        required=False,  # texpasport rasmi biriktirilsa, matn shart emas
        help_text=_("The VIN is in the registration certificate. With it the manager finds exactly the right part."),
        widget=forms.TextInput(
            attrs={"autocomplete": "off", "autocapitalize": "characters", "spellcheck": "false",
                   "placeholder": _("e.g. Toyota Camry 2018"), "data-required": "", "data-msg-required": VEHICLE_ERROR}
        ),
    )
    parts = forms.CharField(
        label=_("Which part do you need?"),
        max_length=3000,
        error_messages={"required": PARTS_ERROR},
        help_text=_("Several parts? Write each one on a new line."),
        widget=forms.Textarea(
            attrs={"rows": 2, "placeholder": _("e.g. front shock absorber"), "data-msg-required": PARTS_ERROR}
        ),
    )
    phone = forms.CharField(
        label=_("Phone"),
        max_length=32,
        error_messages={"required": _("Enter your phone number.")},
        widget=forms.TextInput(
            attrs={"type": "tel", "autocomplete": "tel", "inputmode": "tel", "placeholder": "+998 90 123 45 67",
                   "pattern": PHONE_PATTERN, "data-msg-required": _("Enter your phone number."),
                   "data-msg-invalid": PHONE_ERROR}
        ),
    )

    # Ixtiyoriy (yopiq bo'limda)
    registration_photo = image_field(_("Photo of the vehicle registration certificate"))
    part_photo = image_field(_("Photo of the old part"))
    customer_name = forms.CharField(
        label=_("Your name"), max_length=150, required=False, widget=forms.TextInput(attrs={"autocomplete": "name"})
    )
    comment = forms.CharField(
        label=_("Comment for the manager"), required=False, max_length=2000,
        widget=forms.Textarea(attrs={"rows": 2}),
    )
    OPTIONAL_FIELDS = ("registration_photo", "part_photo", "customer_name", "comment")

    consent = forms.BooleanField(
        label=_("I agree to the processing of my personal data"),
        error_messages={"required": CONSENT_ERROR},
        widget=forms.CheckboxInput(attrs={"data-msg-required": CONSENT_ERROR}),
    )

    # Spam tuzog'i (honeypot): odam ko'rmaydi, bot to'ldiradi
    website = forms.CharField(required=False, label="Website")

    def __init__(self, *args, customer=None, **kwargs):
        super().__init__(*args, **kwargs)
        if customer is not None and customer.consent_at:
            del self.fields["consent"]  # kirgan mijoz roziligini ilgari bergan

    @property
    def optional_open(self) -> bool:
        """Ixtiyoriy bo'lim: xato yoki yozilgan matn bo'lsa ochiq ko'rsatiladi (yashirin qolib ketmasin)."""
        return self.is_bound and any(
            self[name].errors or (name in ("customer_name", "comment") and self[name].value())
            for name in self.OPTIONAL_FIELDS
        )

    def clean_parts(self):
        items = parse_parts(self.cleaned_data["parts"])
        if not items:
            raise forms.ValidationError(PARTS_ERROR)
        if len(items) > MAX_PARTS:
            raise forms.ValidationError(_("You can add at most %(num)d parts to one request.") % {"num": MAX_PARTS})
        return items

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data.get("phone"))
        if not phone:
            raise forms.ValidationError(PHONE_ERROR)
        return phone

    def clean(self):
        data = super().clean()
        if data.get("website"):
            # Honeypot to'ldirilgan (bot yoki brauzer avtoto'ldirishi) — umumiy xabar, maydon nomi aytilmaydi
            raise forms.ValidationError(_("The request could not be sent. Please try again."), code="spam")
        if "vehicle" in data and "registration_photo" not in self.errors:
            if not data["vehicle"] and not data.get("registration_photo"):
                self.add_error("vehicle", VEHICLE_ERROR)
        return data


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
