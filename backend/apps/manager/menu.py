"""Panelning "Yana" sahifasidagi boshqaruv bo'limlari: Django admin modellari panel menyusida (faqat ruxsati bor xodimga)."""

from django.apps import apps
from django.conf import settings
from django.urls import reverse
from django.utils.text import capfirst
from django.utils.translation import gettext, override
from django.utils.translation import gettext_lazy as _

ADMIN_SECTIONS = (
    (_("Catalog"), (
        ("catalog.part", "package"), ("catalog.category", "layout-grid"), ("catalog.brand", "shield"),
        ("vehicles.make", "car"), ("vehicles.vehiclemodel", "list"),
    )),
    (_("Prices and supply"), (
        ("suppliers.supplier", "store"), ("suppliers.pricerule", "percent"), ("suppliers.countrylogistics", "globe"),
    )),
    (_("Work with customers"), (("inquiries.replytemplate", "message-circle"),)),
    (_("Website"), (
        ("pages.page", "file-text"), ("core.region", "map-pin"), ("mobile.apprelease", "smartphone"),
    )),
)


def search_terms(*texts) -> str:
    """Panel qidiruvi uchun matnlar barcha tillarda: panel o'zbekcha bo'lsa ham "курс" yoki "rate" bo'yicha topiladi."""
    found = []
    for code, _name in settings.LANGUAGES:
        with override(code):
            for text in texts:
                value = gettext(text) if isinstance(text, str) and text else str(text or "")
                if value and value not in found:
                    found.append(value)
    return " ".join(found)


def settings_index(user) -> list[dict]:
    """"Yana" sahifasidagi qidiruvda biznes sozlamalarining har bir maydoni ham chiqadi."""
    from .staff_forms import BusinessSettingsForm

    if not getattr(user, "is_admin_role", False):
        return []
    url = reverse("manager:settings")
    return [
        {"label": field.label, "group": title, "url": f"{url}#field-{field.html_name}",
         "terms": f"{search_terms(title)} {field_terms(field)}"}
        for title, fields in BusinessSettingsForm().groups()
        for field in fields
    ]


def field_terms(bound_field) -> str:
    model_field = bound_field.form._meta.model._meta.get_field(bound_field.name)
    return search_terms(model_field.verbose_name, bound_field.help_text)


def admin_url(label: str) -> str:
    app_label, model_name = label.split(".")
    return reverse(f"admin:{app_label}_{model_name}_changelist")


def admin_sections(user) -> list[dict]:
    if not getattr(user, "is_admin_role", False):
        return []
    sections = []
    for title, items in ADMIN_SECTIONS:
        rows = []
        for label, icon in items:
            opts = apps.get_model(label)._meta
            if user.has_perm(f"{opts.app_label}.view_{opts.model_name}") or user.has_perm(
                f"{opts.app_label}.change_{opts.model_name}"
            ):
                rows.append({
                    "label": capfirst(opts.verbose_name_plural), "icon": icon, "url": admin_url(label),
                    "terms": search_terms(opts.verbose_name_plural),
                })
        if rows:
            sections.append({"title": title, "rows": rows})
    return sections
