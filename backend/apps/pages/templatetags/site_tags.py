"""Sayt shablonlari uchun teglar: hreflang havolalari, canonical manzil, garaj ma'lumoti."""

from django import template
from django.conf import settings
from django.urls import translate_url

register = template.Library()


def _path_for(request, lang_code: str) -> str:
    return translate_url(request.path, lang_code)


@register.simple_tag(takes_context=True)
def canonical_url(context):
    request = context.get("request")
    if request is None:
        return settings.SITE_URL + "/"
    return settings.SITE_URL + request.path


@register.simple_tag(takes_context=True)
def hreflang_alternates(context):
    """[(hreflang, to'liq manzil)] — 4 til va x-default (asosiy til)."""
    request = context.get("request")
    if request is None:
        return []
    result = []
    for code, _name in settings.LANGUAGES:
        result.append((bcp47(code), settings.SITE_URL + _path_for(request, code)))
    result.append(("x-default", settings.SITE_URL + _path_for(request, settings.LANGUAGE_CODE)))
    return result


@register.simple_tag(takes_context=True)
def customer_garage(context):
    """Kirgan mijozning garaji (JS uchun lug'atlar ro'yxati). Kirmagan bo'lsa bo'sh ro'yxat."""
    request = context.get("request")
    customer = getattr(request, "customer", None) if request else None
    if not customer:
        return []
    vehicles = customer.garage.select_related("make", "model").all()
    data = []
    for vehicle in vehicles:
        item = vehicle.as_dict()
        item["makeName"] = vehicle.make.name if vehicle.make else ""
        item["modelName"] = vehicle.model.name if vehicle.model else ""
        item["vehicleType"] = vehicle.vehicle_type_id or (vehicle.model.vehicle_type_id if vehicle.model else None)
        data.append(item)
    return data


@register.simple_tag(takes_context=True)
def primary_vehicle(context):
    request = context.get("request")
    customer = getattr(request, "customer", None) if request else None
    if not customer:
        return None
    return customer.garage.select_related("make", "model").filter(is_primary=True).first()


@register.filter
def page_query(request, page_number):
    """Sahifalash havolasi: joriy GET parametrlari saqlanadi, faqat `page` almashadi."""
    params = request.GET.copy()
    params["page"] = page_number
    return "?" + params.urlencode()


@register.filter
def bcp47(lang_code: str) -> str:
    """Django til kodi → BCP 47 (hreflang, <html lang>): "uz-cyrl" → "uz-Cyrl"."""
    if lang_code == "uz-cyrl":
        return "uz-Cyrl"
    return lang_code or "uz"
