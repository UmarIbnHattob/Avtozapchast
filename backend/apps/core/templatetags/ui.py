"""Dizayn tizimi shablon yordamchilari (design/design-system.md).

- ``{% icon "search" %}`` — Lucide ikonkasi (static/img/icons.svg spraytidan), standart holda ``aria-hidden``.
  Noma'lum nom — "package" (ogohlantirish jurnalga). Parametrlar: ``size=16|20|24``, ``label="..."`` (ma'noli ikonka — ``role="img"`` va ``aria-label``),
  ``class="..."`` (qo'shimcha klass).
- ``{{ order|status_badge }}`` / ``{{ code|status_badge:"inquiry" }}`` — holat belgisi klasslari (§3.6):
  ``<span class="{{ order|status_badge }}">{{ order.get_status_display }}</span>``.
- ``{% theme_script %}`` — <head> dagi bo'yashdan oldingi skript (mavzu, localStorage).
"""

from __future__ import annotations

import logging
import re
from functools import lru_cache

from django import template
from django.conf import settings
from django.templatetags.static import static
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from apps.core import utils

logger = logging.getLogger(__name__)
register = template.Library()

SPRITE = "img/icons.svg"
FALLBACK_ICON = "package"
ICON_SIZES = (16, 20, 24)


@lru_cache(maxsize=1)
def icon_names() -> frozenset[str]:
    """Spraytdagi ikonka nomlari (tools/design-assets/build.mjs yaratadi)."""
    path = settings.BASE_DIR / "static" / SPRITE
    return frozenset(re.findall(r'<symbol id="([a-z0-9-]+)"', path.read_text(encoding="utf-8")))


@register.filter
def social_handle(value):
    """Telegram/Instagram nomi: "nom" → "@nom"; telefon raqami bo'lsa — "@" siz."""
    return utils.social_handle(value)


@register.simple_tag
def icon(name, size=20, label="", **attrs):
    """Inline SVG ikonka. Noma'lum nom — xato (sahifa testlarida darhol ko'rinadi)."""
    if name not in icon_names():
        # Ma'lumotdan kelgan nom (masalan, kategoriya ikonkasi) sahifani buzmasin — "package" bilan almashtiriladi.
        # Shablonlardagi nomlar testda tekshiriladi (test_templates_use_known_icons_only).
        logger.warning("Noma'lum ikonka: %r (tools/design-assets/build.mjs dagi ICONS ro'yxatiga qo'shing)", name)
        name = FALLBACK_ICON
    return _icon_html(static(SPRITE), name, int(size), str(label), str(attrs.get("class") or ""))


@lru_cache(maxsize=2048)
def _icon_html(sprite: str, name: str, size: int, label: str, css: str):
    """Bir sahifada 60–130 ta ikonka bor, turlari esa oz — tayyor HTML xotiradan olinadi."""
    classes = "icon" + (f" icon-{size}" if size in ICON_SIZES and size != 20 else "")
    if css:
        classes += " " + css
    href = f"{sprite}#{name}"
    if label:
        a11y = format_html('role="img" aria-label="{}"', label)
    else:
        a11y = mark_safe('aria-hidden="true"')
    return format_html(
        '<svg class="{}" width="{}" height="{}" {} focusable="false"><use href="{}"></use></svg>',
        classes, size, size, a11y, href,
    )


# --- Holat belgilari (§3.6): filled = hozir harakat kerak, soft = jarayonda, outline = yakuniy ---
BADGE_TREATMENTS = {
    "inquiry": {
        "new": "info",
        "in_review": "neutral",
        "needs_info": "soft-warning",
        "quoted": "soft-info",
        "accepted": "soft-success",
        "not_found": "outline-neutral",
        "rejected": "soft-danger",
    },
    "order": {
        "to_confirm": "info",
        "awaiting_advance": "soft-warning",
        "advance_received": "soft-success",
        "ordered_abroad": "neutral",
        "in_transit": "soft-info",
        "at_customs": "soft-warning",
        "arrived": "soft-success",
        "shipped": "info",
        "ready_for_pickup": "info",
        "completed": "outline-success",
        "cancelled": "soft-danger",
        "returned": "outline-neutral",
    },
    # Spetsifikatsiyada yo'q — xuddi shu mantiq bo'yicha (IMPLEMENTATION_NOTES.md)
    "returnrequest": {
        "requested": "soft-warning",
        "approved": "soft-info",
        "rejected": "soft-danger",
        "refunded": "outline-success",
    },
    "paymentclaim": {
        "pending": "soft-info",
        "confirmed": "soft-success",
        "rejected": "soft-danger",
    },
    "payment": {
        "pending": "soft-warning",
        "confirmed": "soft-success",
        "cancelled": "outline-neutral",
    },
    # Variant turi (§3.3): Original = success, Analog = info, Ishlatilgan = warning
    "quote": {
        "original": "original",
        "analog": "analog",
        "used": "used",
    },
}
BADGE_KIND_ALIASES = {"return": "returnrequest", "claim": "paymentclaim", "kind": "quote", "inquiryquote": "quote"}


@register.filter
def status_badge(value, kind=""):
    """Holat kodi (yoki model obyekti) → "badge badge-<treatment>".

    ``{{ order|status_badge }}`` — model nomidan aniqlanadi (Inquiry, Order, ReturnRequest, PaymentClaim, Payment);
    ``{{ quote.kind|status_badge:"quote" }}``; ``{{ inquiry.channel|status_badge:"channel" }}`` — doim neytral.
    """
    kind = BADGE_KIND_ALIASES.get(kind, kind)
    code = value
    meta = getattr(value, "_meta", None)
    if meta is not None:
        kind = kind or meta.model_name
        code = value.kind if kind == "quote" else getattr(value, "status", "")
    code = str(code or "")
    if kind == "channel":
        return "badge badge-neutral"
    if kind:
        treatment = BADGE_TREATMENTS.get(kind, {}).get(code)
    else:
        treatment = BADGE_TREATMENTS["inquiry"].get(code) or BADGE_TREATMENTS["order"].get(code)
    return f"badge badge-{treatment or 'neutral'}"


# --- Mavzu: bo'yashdan oldin <html data-theme> (localStorage "zap.theme": dark | light | system) ---
THEME_STORAGE_KEY = "zap.theme"
THEME_SCRIPT = (
    "(function(){var d=document.documentElement,t=null,m;"
    "try{t=localStorage.getItem('" + THEME_STORAGE_KEY + "')}catch(e){}"
    # Telegram Mini App: Telegram mavzusi ustun (tgapp.js keyin aniq qiymatni qo'yadi) — miltillamasligi uchun
    # fon rangini manzil "hash"idan yoki Telegram sessiyasidan olamiz
    "if(d.hasAttribute('data-tg')||/tgWebAppData=/.test(location.hash)){try{"
    "m=/tgWebAppThemeParams=([^&]*)/.exec(location.hash);"
    "m=m?decodeURIComponent(m[1]):JSON.parse(sessionStorage.getItem('__telegram__initParams')||'{}').tgWebAppThemeParams;"
    "m=JSON.parse(m).bg_color.replace('#','');"
    "t=(parseInt(m.substr(0,2),16)*299+parseInt(m.substr(2,2),16)*587+parseInt(m.substr(4,2),16)*114)/1000<128?'dark':'light'"
    "}catch(e){}}"
    "if(t!=='dark'&&t!=='light'){t=window.matchMedia&&matchMedia('(prefers-color-scheme: light)').matches?'light':'dark'}"
    "d.setAttribute('data-theme',t);"
    "d.classList.remove('no-js');d.classList.add('js')})();"
)


@register.simple_tag
def theme_script():
    """Inline skript: mavzuni birinchi bo'yashdan oldin qo'yadi (miltillash yo'q). <head> da, CSS dan oldin."""
    return mark_safe(f"<script>{THEME_SCRIPT}</script>")
