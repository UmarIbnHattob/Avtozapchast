"""Menejer paneli shablon yordamchilari."""

from django import template
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.manager import menu

register = template.Library()


@register.filter
def age(value):
    """Qisqa yosh: "5 min", "3 h", "2 d" — kartochkada joy kam."""
    if not value:
        return ""
    seconds = int((timezone.now() - value).total_seconds())
    if seconds < 60:
        return _("now")
    minutes = seconds // 60
    if minutes < 60:
        return _("%(n)s min") % {"n": minutes}
    hours = minutes // 60
    if hours < 24:
        return _("%(n)s h") % {"n": hours}
    return _("%(n)s d") % {"n": hours // 24}


@register.filter
def is_old(value, hours=24):
    """Javobsiz qolgan so'rovni ajratib ko'rsatish uchun."""
    if not value:
        return False
    return (timezone.now() - value).total_seconds() > int(hours) * 3600


@register.filter
def tel(phone):
    return "tel:" + "".join(ch for ch in str(phone or "") if ch.isdigit() or ch == "+")


@register.simple_tag
def qs_with(querystring, **kwargs):
    """Joriy so'rov parametrlariga qiymat qo'shib/almashtirib URL qatorini qaytaradi."""
    from django.http import QueryDict

    params = QueryDict(querystring or "", mutable=True)
    for key, value in kwargs.items():
        if value in (None, ""):
            params.pop(key, None)
        else:
            params[key] = value
    params.pop("page", None)
    encoded = params.urlencode()
    return "?" + encoded if encoded else "?"


@register.simple_tag
def manager_alerts():
    """Yuqori paneldagi bildirishnoma tugmasi uchun: yangi so'rovlar va tasdiqlanmagan to'lovlar soni."""
    from apps.inquiries.models import Inquiry
    from apps.orders.models import PaymentClaim

    new = Inquiry.objects.filter(status=Inquiry.Status.NEW).count()
    claims = PaymentClaim.objects.filter(status=PaymentClaim.Status.PENDING).count()
    return {"new": new, "claims": claims, "total": new + claims}


@register.simple_tag
def search_terms(*msgids):
    """Panel qidiruvi: berilgan matnlarning barcha tillardagi tarjimasi (data-search atributi uchun)."""
    return menu.search_terms(*msgids)


@register.filter
def field_terms(bound_field):
    return menu.field_terms(bound_field)
