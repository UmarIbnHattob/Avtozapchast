"""Shablon filtrlari: pul, sana, til almashtirish havolasi."""

from django import template
from django.urls import translate_url
from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.core.utils import format_amount

register = template.Library()


@register.filter
def amount(value):
    """1234567 → "1 234 567"."""
    return format_amount(value)


@register.filter
def som(value):
    """1234567 → "1 234 567 so'm" (joriy tilda)."""
    if value is None or value == "":
        return ""
    return _("%(amount)s so'm") % {"amount": format_amount(value)}


@register.filter
def isodate(value):
    return value.isoformat() if value else ""


@register.filter
def humandate(value):
    """Sana joriy tilda: 25.12.2026."""
    if not value:
        return ""
    return date_format(value, "d.m.Y")


@register.simple_tag(takes_context=True)
def switch_lang_url(context, lang_code):
    request = context["request"]
    return translate_url(request.get_full_path(), lang_code)


@register.filter
def get_item(mapping, key):
    try:
        return mapping.get(key)
    except AttributeError:
        return None
