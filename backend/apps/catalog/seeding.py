"""Kategoriyalar daraxtini bazaga yozish (`seed_categories` va `seed_reference` buyruqlari ishlatadi).

Qoidalar:
- slug bo'yicha: yo'q bo'lsa — yaratiladi, bor bo'lsa — nomlar va kalit so'zlar yangilanadi.
- `keep_edits=True` — admin o'zgartirgan nomlar, ota kategoriya, tartib va ikonkaga tegilmaydi (faqat bo'sh yoki
  oldingi versiya yozgan qiymatlar yangilanadi). Kalit so'zlar har doim BIRLASHTIRILADI (admin qo'shganlari qoladi).
- Hech qachon o'chirmaydi. `prune=True` — daraxtda yo'q va qismi yo'q kategoriyalar faolsizlantiriladi.
- Eski slug lar (`LEGACY_SLUGS`) yangi daraxtga ko'chiriladi — mavjud qismlar va narx qoidalari o'z joyida qoladi.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.apps import apps
from django.db import transaction

from apps.core.utils import latin_to_cyrillic

from .category_tree import CATEGORY_TREE, LEGACY_NAMES, LEGACY_SLUGS, Node, iter_nodes
from .models import Category, Part

LANG_FIELDS = ("uz", "uz_cyrl", "ru", "en")


@dataclass
class SeedStats:
    created: int = 0
    updated: int = 0
    renamed: int = 0
    merged: int = 0
    moved_parts: int = 0
    deactivated: int = 0

    def __str__(self):
        return (f"+{self.created} yangi, {self.updated} yangilandi, {self.renamed} eski slug ko'chirildi, "
                f"{self.merged} birlashtirildi ({self.moved_parts} qism), {self.deactivated} faolsizlantirildi")


def tree_slugs() -> set[str]:
    return {node.slug for node, *_ in iter_nodes(CATEGORY_TREE)}


def merge_keywords(*values: str) -> str:
    """Vergul bilan ajratilgan ro'yxatlarni takrorsiz birlashtiradi (tartib saqlanadi)."""
    seen, result = set(), []
    for value in values:
        for item in (value or "").split(","):
            item = " ".join(item.split())
            if item and item.lower() not in seen:
                seen.add(item.lower())
                result.append(item)
    return ", ".join(result)


def node_names(node: Node) -> dict[str, str]:
    return {"uz": node.uz, "uz_cyrl": node.uz_cyrl, "ru": node.ru, "en": node.en}


def node_keywords(node: Node) -> dict[str, str]:
    return {
        "uz": node.keywords_uz,
        "uz_cyrl": latin_to_cyrillic(node.keywords_uz) if node.keywords_uz else "",
        "ru": node.keywords_ru,
        "en": node.keywords_en,
    }


def _legacy_names(slug: str) -> dict[str, set[str]]:
    """Oldingi versiyalar shu slug ga yozgan nomlar (admin tegmagan bo'lsa — yangilash mumkin)."""
    old = {}
    for old_slug, new_slug in LEGACY_SLUGS.items():
        if new_slug == slug and old_slug in LEGACY_NAMES:
            for lang, value in zip(LANG_FIELDS, LEGACY_NAMES[old_slug]):
                old.setdefault(lang, set()).add(value)
    return old


def apply_legacy_slugs(stats: SeedStats) -> None:
    PriceRule = apps.get_model("suppliers", "PriceRule") if apps.is_installed("apps.suppliers") else None
    for old_slug, new_slug in LEGACY_SLUGS.items():
        if old_slug == new_slug:
            continue
        old = Category.objects.filter(slug=old_slug).first()
        if old is None:
            continue
        new = Category.objects.filter(slug=new_slug).first()
        if new is None:
            old.slug = new_slug  # id o'zgarmaydi — qismlar, narx qoidalari va bolalar joyida qoladi
            old.save()
            stats.renamed += 1
            continue
        stats.moved_parts += Part.objects.filter(category=old).update(category=new)
        if PriceRule is not None:
            PriceRule.objects.filter(category=old).update(category=new)
        for child in Category.objects.filter(parent=old):
            child.parent = new
            child.save()
        if old.is_active:
            old.is_active = False
            old.save()
        stats.merged += 1


def _sync_node(obj: Category, node: Node, parent: Category | None, sort_order: int, keep_edits: bool) -> bool:
    changed = False
    legacy = _legacy_names(node.slug) if keep_edits else {}
    for lang, value in node_names(node).items():
        field = f"name_{lang}"
        current = getattr(obj, field) or ""
        if current == value:
            continue
        if not keep_edits or not current or current in legacy.get(lang, ()):
            setattr(obj, field, value)
            changed = True
    for lang, value in node_keywords(node).items():
        field = f"keywords_{lang}"
        current = getattr(obj, field) or ""
        merged = merge_keywords(value, current)
        if merged != current:
            setattr(obj, field, merged)
            changed = True
    if not keep_edits:
        targets = {"parent_id": parent.pk if parent else None, "sort_order": sort_order, "icon": node.icon}
    else:
        targets = {"icon": node.icon} if node.icon and not obj.icon else {}
    for field, value in targets.items():
        if getattr(obj, field) != value:
            setattr(obj, field, value)
            changed = True
    return changed


@transaction.atomic
def seed_category_tree(*, keep_edits: bool = False, prune: bool = False) -> SeedStats:
    from .services import clear_category_search_index

    stats = SeedStats()
    apply_legacy_slugs(stats)
    by_slug: dict[str, Category] = {}
    for node, parent_node, _level, sort_order in iter_nodes(CATEGORY_TREE):
        parent = by_slug[parent_node.slug] if parent_node else None
        obj = Category.objects.filter(slug=node.slug).first()
        if obj is None:
            names, keywords = node_names(node), node_keywords(node)
            obj = Category(slug=node.slug, parent=parent, sort_order=sort_order, icon=node.icon, is_active=True)
            for lang in LANG_FIELDS:
                setattr(obj, f"name_{lang}", names[lang])
                setattr(obj, f"keywords_{lang}", merge_keywords(keywords[lang]))
            obj.save()
            stats.created += 1
        elif _sync_node(obj, node, parent, sort_order, keep_edits):
            obj.save()
            stats.updated += 1
        by_slug[node.slug] = obj
    if prune:
        stats.deactivated = prune_unknown()
    clear_category_search_index()
    return stats


def prune_unknown() -> int:
    """Daraxtda yo'q va (ichki kategoriyalari bilan birga) qismi yo'q faol kategoriyalarni faolsizlantiradi."""
    known = tree_slugs() | set(LEGACY_SLUGS)
    count = 0
    for category in Category.objects.filter(is_active=True).exclude(slug__in=known).order_by("-level"):
        if Part.objects.filter(category_id__in=category.descendant_ids()).exists():
            continue
        if Category.objects.filter(parent=category, is_active=True).exists():
            continue
        category.is_active = False
        category.save()
        count += 1
    return count
