"""Katalog shablon yordamchilari.

    {% load catalog_tags %}

- ``{% category_tree as groups %}`` — faol yuqori guruhlar; har birida ``.subcategories``, ``.part_count``,
  ``.icon_name``, ``.get_absolute_url``. Parametrlar: ``only_with_parts=True`` (qismi borlarigina), ``depth=1|2|3``.
- ``{% part_picture image "card" %}`` — ``<picture>`` (WebP + JPEG zaxira, aniq width/height, lazy). ``image`` —
  PartImage yoki Part (asosiy rasmi olinadi) yoki None (kategoriya ikonkali plitka). O'lchamlar: thumb 192×192,
  card 640×480, medium 960×720, large 1600×1200. Qo'shimcha: ``class="..."``, ``sizes="..."``, ``alt="..."``, ``eager=True``
  (birinchi ekrandagi rasm: loading="eager" fetchpriority="high"), ``icon="..."`` (zaxira ikonka).
- ``{% suggested_categories q as cats %}`` — "Balki siz shu kategoriyani qidiryapsiz?" (eng ko'pi 3 ta).
"""

from __future__ import annotations

from django import template
from django.templatetags.static import static
from django.utils.html import format_html
from django.utils.translation import gettext as _

from ..images import RENDITIONS
from ..models import DEFAULT_CATEGORY_ICON, Category, Part, PartImage
from ..services import catalog_version as get_catalog_version
from ..services import match_categories

register = template.Library()

SPRITE = "img/icons.svg"

# Standart `sizes` (dizayn tarmog'iga qarab `sizes="..."` bilan o'zgartiring)
DEFAULT_SIZES = {
    "thumb": "96px",
    "card": "(min-width: 1200px) 300px, (min-width: 768px) 33vw, 50vw",
    "large": "(min-width: 1024px) 50vw, 100vw",
}
# srcset ga qo'shiladigan o'lchamlar (kichigidan kattasiga)
SRCSET = {"thumb": ("thumb",), "card": ("card", "medium", "large"), "large": ("card", "medium", "large")}


@register.simple_tag
def category_tree(only_with_parts=False, depth=3):
    return Category.objects.tree(only_with_parts=bool(only_with_parts), max_depth=int(depth) if depth else None)


@register.simple_tag
def catalog_version():
    """Kesh kaliti uchun: ``{% catalog_version as cv %}{% cache 300 nom LANG cv %}…{% endcache %}``."""
    return get_catalog_version()


@register.simple_tag
def suggested_categories(query, limit=3):
    return match_categories(query or "", limit=int(limit))


def _sprite_icon(name: str) -> str:
    """Spraytda bor ikonka nomi (yo'q bo'lsa — "package"; u ham yo'q bo'lsa — bo'sh)."""
    try:
        from apps.core.templatetags.ui import icon_names

        names = icon_names()
    except Exception:  # noqa: BLE001 — sprayt hali yo'q (testlar): nomni o'zgartirmaymiz
        return name
    if name in names:
        return name
    return DEFAULT_CATEGORY_ICON if DEFAULT_CATEGORY_ICON in names else ""


def _placeholder(size: str, label: str, icon: str, css: str):
    width, height = RENDITIONS[size]
    icon = _sprite_icon(icon or DEFAULT_CATEGORY_ICON)
    svg = format_html(
        '<svg class="icon icon-24" width="24" height="24" aria-hidden="true" focusable="false">'
        '<use href="{}#{}"></use></svg>', static(SPRITE), icon,
    ) if icon else ""
    return format_html(
        '<span class="part-picture part-picture--{} part-picture--empty{}" role="img" aria-label="{}" '
        'style="aspect-ratio: {} / {}">{}</span>',
        size, f" {css}" if css else "", label, width, height, svg,
    )


@register.simple_tag
def part_picture(obj, size="card", **kwargs):
    if size not in SRCSET:
        raise template.TemplateSyntaxError(f"part_picture: noma'lum o'lcham {size!r} ({', '.join(SRCSET)})")
    css = kwargs.get("class", "")
    icon = kwargs.get("icon", "")
    image = obj
    if isinstance(obj, Part):
        image = obj.main_image
        icon = icon or obj.placeholder_icon
        alt_default = obj.name
    else:
        alt_default = ""
    if not isinstance(image, PartImage) or not image.image:
        return _placeholder(size, kwargs.get("alt") or alt_default or _("No photo yet"), icon, css)

    alt = kwargs.get("alt") or image.alt_text
    eager = bool(kwargs.get("eager"))
    sizes = kwargs.get("sizes") or DEFAULT_SIZES[size]
    main = image.rendition(size)
    loading = format_html('loading="eager" fetchpriority="high"') if eager else format_html('loading="lazy"')
    classes = f"part-picture part-picture--{size}" + (f" {css}" if css else "")
    if not main.webp:  # ishlov berilmagan rasm — oddiy <img>, plitka va object-fit: contain CSS da
        return format_html(
            '<picture class="{}"><img src="{}" width="{}" height="{}" alt="{}" {} decoding="async"></picture>',
            classes, main.jpg, main.width, main.height, alt, loading,
        )
    # Eski rasmlarda yangi o'lcham hali yasalmagan bo'lishi mumkin (rebuild_part_images --missing) — tashlab ketiladi
    variants = [v for v in (image.rendition(name) for name in SRCSET[size]) if v.webp]
    if len(variants) == 1:
        webp_srcset, jpg_srcset, sizes_attr = variants[0].webp, variants[0].jpg, ""
    else:
        webp_srcset = ", ".join(f"{v.webp} {v.width}w" for v in variants)
        jpg_srcset = ", ".join(f"{v.jpg} {v.width}w" for v in variants)
        sizes_attr = sizes
    sizes_html = format_html(' sizes="{}"', sizes_attr) if sizes_attr else ""
    return format_html(
        '<picture class="{}"><source type="image/webp" srcset="{}"{}>'
        '<img src="{}" srcset="{}"{} width="{}" height="{}" alt="{}" {} decoding="async"></picture>',
        classes, webp_srcset, sizes_html, main.jpg, jpg_srcset, sizes_html, main.width, main.height, alt, loading,
    )


@register.simple_tag
def category_breadcrumbs(category):
    """[(nom, url), ...] — yuqori guruhdan joriy kategoriyagacha."""
    if not category:
        return []
    return [(c.name, c.get_absolute_url()) for c in category.breadcrumbs()]

