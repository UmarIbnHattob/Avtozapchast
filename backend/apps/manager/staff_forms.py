"""Xodimlar (faqat ega) va biznes sozlamalari (ega va adminlar) shakllari — telefon ekrani uchun."""

import re
import secrets
import string

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from apps.core.models import BusinessSettings
from apps.core.utils import clean_social_username

from .forms import DEC, NUM, DecimalInputField, MoneyField

User = get_user_model()

# Ega boshqa ega yarata olmaydi — panelda faqat shu ikki rol
ASSIGNABLE_ROLES = [(User.Role.ADMIN, _("Administrator")), (User.Role.MANAGER, _("Manager"))]

# Vaqtinchalik parol: chalkash belgilar (0/O, 1/l/I) yo'q
_PASSWORD_ALPHABET = "".join(c for c in string.ascii_letters + string.digits if c not in "0O1lI")


def generate_password(user=None, length: int = 12) -> str:
    """Parol validatorlaridan o'tadigan tasodifiy vaqtinchalik parol (xxxx-xxxx-xxxx)."""
    for _attempt in range(20):
        raw = "".join(secrets.choice(_PASSWORD_ALPHABET) for _i in range(length))
        password = "-".join(raw[i:i + 4] for i in range(0, length, 4))
        try:
            validate_password(password, user)
        except ValidationError:
            continue
        return password
    raise RuntimeError("could not generate a valid password")


TELEGRAM_ID_HELP = _(
    "Numbers only. To find it: open Telegram, write to @userinfobot — it replies with your ID. "
    "Needed for new request notifications and the bot's quick buttons."
)


class _StaffFieldsMixin:
    """Telegram ID va telefonni tozalash (ikkala shaklda bir xil)."""

    def _setup_common(self):
        if "telegram_id" in self.fields:
            field = self.fields["telegram_id"]
            field.widget = forms.TextInput(attrs={**NUM, "placeholder": "123456789"})
            field.min_value = 1
            field.help_text = TELEGRAM_ID_HELP
        if "phone" in self.fields:
            self.fields["phone"].widget = forms.TextInput(attrs={"type": "tel", "inputmode": "tel",
                                                                 "autocomplete": "off"})
        if "first_name" in self.fields:
            self.fields["first_name"].label = _("Name")
            self.fields["first_name"].required = True
            self.fields["first_name"].help_text = _("Shown in notifications and on requests.")

    def clean_telegram_id(self):
        value = self.cleaned_data.get("telegram_id")
        if value is not None and value <= 0:
            raise forms.ValidationError(_(
                "Telegram ID must be a positive number (a personal account ID, not a group chat)."
            ))
        return value

    def clean_phone(self):
        return (self.cleaned_data.get("phone") or "").strip()


class StaffCreateForm(_StaffFieldsMixin, forms.ModelForm):
    role = forms.ChoiceField(label=_("Role"), choices=ASSIGNABLE_ROLES, initial=User.Role.MANAGER,
                             widget=forms.RadioSelect)
    password = forms.CharField(
        label=_("Password"), required=False, strip=False,
        widget=forms.TextInput(attrs={"autocomplete": "new-password", "autocapitalize": "none"}),
        help_text=_("Leave empty to generate a temporary password. It is shown once — pass it to the employee."),
    )

    class Meta:
        model = User
        fields = ("first_name", "username", "role", "telegram_id", "phone", "receives_notifications")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._setup_common()
        self.fields["username"].widget.attrs.update({"autocapitalize": "none", "autocomplete": "off"})
        self.fields["username"].help_text = _("Used to sign in. Letters, digits and @ . + - _ only, no spaces.")
        self.fields["receives_notifications"].initial = True

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(_("This username is already taken."))
        return username

    def clean_password(self):
        password = self.cleaned_data.get("password") or ""
        if password:
            candidate = User(username=self.data.get("username", ""), first_name=self.data.get("first_name", ""))
            validate_password(password, candidate)
        return password

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = self.cleaned_data["role"]
        user.is_staff = True
        user.is_active = True
        self.generated_password = ""
        password = self.cleaned_data.get("password")
        if not password:
            password = self.generated_password = generate_password(user)
        user.set_password(password)
        if commit:
            user.save()
        return user


class StaffEditForm(_StaffFieldsMixin, forms.ModelForm):
    role = forms.ChoiceField(label=_("Role"), choices=ASSIGNABLE_ROLES, widget=forms.RadioSelect)

    class Meta:
        model = User
        fields = ("first_name", "role", "telegram_id", "phone", "receives_notifications")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._setup_common()
        if self.instance.is_owner:
            # Ega o'z rolini panelda o'zgartirmaydi (egalik — buyruq orqali o'tkaziladi)
            del self.fields["role"]

    def save(self, commit=True):
        user = super().save(commit=False)
        if "role" in self.fields:
            user.role = self.cleaned_data["role"]
        if commit:
            user.save()
        return user


class PasswordSetForm(forms.Form):
    password = forms.CharField(
        label=_("New password"), required=False, strip=False,
        widget=forms.TextInput(attrs={"autocomplete": "new-password", "autocapitalize": "none"}),
        help_text=_("Leave empty to generate a temporary password."),
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_password(self):
        password = self.cleaned_data.get("password") or ""
        if password:
            validate_password(password, self.user)
        return password


# --- Biznes sozlamalari ------------------------------------------------------------------------------

# Panelda ko'rsatiladigan maydonlar (aniq ro'yxat — yangi maydon avtomatik qo'shilmaydi)
SETTINGS_GROUPS = (
    (_("Prices"), ("default_markup_percent", "price_rounding", "quote_valid_days")),
    (_("Advance payment"), (
        "advance_threshold", "advance_percent_low", "advance_percent_high", "threshold_includes_delivery",
        "advance_includes_shipping",
    )),
    (_("Cancellation and returns"), (
        "cancellation_commission_percent", "return_commission_percent", "return_commission_base",
        "manager_error_return_commission_percent", "refund_shipping_on_defect",
        "return_period_days", "return_period_business_days",
    )),
    (_("Lead time"), (
        "lead_time_min_days", "lead_time_max_days", "stock_lead_time_min_days",
        "stock_lead_time_max_days", "saturday_is_workday",
    )),
    (_("Contacts"), (
        "contact_phone", "telegram_username", "instagram_username",
        "working_hours_uz", "working_hours_uz_cyrl", "working_hours_ru", "working_hours_en",
    )),
    (_("Advance payment instructions"), (
        "payment_instructions_uz", "payment_instructions_uz_cyrl", "payment_instructions_ru",
        "payment_instructions_en",
    )),
    (_("Payment by QR"), ("payment_receipt_required",)),
    (_("Reminders"), (
        "reminders_enabled", "reminder_from_hour", "reminder_to_hour", "reminder_new_minutes",
        "reminder_review_hours", "reminder_repeat_hours", "reminder_quote_days", "reminder_expiry_enabled",
    )),
    (_("Notifications and services"), ("sms_notifications_enabled", "auto_currency_rates")),
    (_("Personal data"), ("photo_retention_days",)),
)
SETTINGS_FIELDS = tuple(name for _title, names in SETTINGS_GROUPS for name in names)

_LANGUAGE_SUFFIX = {"uz": "O‘zbekcha", "uz_cyrl": "Ўзбекча", "ru": "Русский", "en": "English"}
_INT_FIELDS = (
    "advance_percent_low", "advance_percent_high", "cancellation_commission_percent", "return_commission_percent",
    "manager_error_return_commission_percent", "return_period_days", "lead_time_min_days", "lead_time_max_days",
    "stock_lead_time_min_days", "stock_lead_time_max_days",
    "quote_valid_days", "photo_retention_days", "reminder_from_hour", "reminder_to_hour", "reminder_new_minutes",
    "reminder_review_hours", "reminder_repeat_hours", "reminder_quote_days",
)


class SocialUsernameField(forms.CharField):
    """To'liq havola qo'yilsa ham faqat username qoladi; uzunlik tozalangandan keyin tekshiriladi."""

    def to_python(self, value):
        return clean_social_username(super().to_python(value))

    def widget_attrs(self, widget):
        attrs = super().widget_attrs(widget)
        attrs.pop("maxlength", None)  # brauzer uzun havolani kesib qo'ymasin
        return attrs


class BusinessSettingsForm(forms.ModelForm):
    class Meta:
        model = BusinessSettings
        fields = SETTINGS_FIELDS
        field_classes = {
            "advance_threshold": MoneyField, "price_rounding": MoneyField,
            "default_markup_percent": DecimalInputField,
            "telegram_username": SocialUsernameField, "instagram_username": SocialUsernameField,
        }
        widgets = {
            "advance_threshold": forms.TextInput(attrs=NUM),
            "price_rounding": forms.TextInput(attrs=NUM),
            "default_markup_percent": forms.TextInput(attrs=DEC),
            "return_commission_base": forms.RadioSelect,
            **{name: forms.TextInput(attrs=NUM) for name in _INT_FIELDS},
            "contact_phone": forms.TextInput(attrs={"type": "tel", "inputmode": "tel", "autocomplete": "off"}),
            **{f"payment_instructions_{code}": forms.Textarea(attrs={"rows": 4})
               for code in ("uz", "uz_cyrl", "ru", "en")},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            for prefix in ("working_hours_", "payment_instructions_"):
                if name.startswith(prefix):
                    code = name[len(prefix):]
                    label = re.sub(r"\s*\[[^\]]+\]$", "", str(field.label))  # modeltranslation "[uz]" qo'shimchasi
                    field.label = f"{label} · {_LANGUAGE_SUFFIX.get(code, code)}"
                    break
        markup = self.fields["default_markup_percent"]
        markup.help_text = _(
            "Used when no price rule matches. 0 means no markup — a warning is shown on the price form. "
            "The manager can still change the markup on each price."
        )
        self.fields["telegram_username"].help_text = _("Without @, for example: autozapchast_uz")
        self.fields["instagram_username"].help_text = _("Without @.")

    def groups(self):
        """Shablon uchun: [(sarlavha, [BoundField, ...]), ...]"""
        return [(title, [self[name] for name in names if name in self.fields]) for title, names in SETTINGS_GROUPS]

