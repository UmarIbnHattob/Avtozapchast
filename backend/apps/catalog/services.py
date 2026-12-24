"""Katalog qidiruvi (raqam, nom, kategoriya nomlari va kalit so'zlari) va garaj bo'yicha filtr."""

import re
import uuid
from difflib import SequenceMatcher
from functools import lru_cache

from django.core.cache import cache
from django.db.models import Q, QuerySet
from django.utils.translation import get_language

from apps.core.utils import clean_part_number

from .models import Category, Part, PartCross


def name_field_lookup(prefix: str = "name") -> list[str]:
    """Joriy til va zaxira tillar bo'yicha tarjima maydonlari nomlari."""
    lang = (get_language() or "uz").replace("-", "_")
    fields = [f"{prefix}_{lang}"]
    for fallback in ("uz", "ru", "en", "uz_cyrl"):
        name = f"{prefix}_{fallback}"
        if name not in fields:
            fields.append(name)
    return fields


def filter_for_vehicle(qs: QuerySet, make_id=None, model_id=None, year=None) -> QuerySet:
    """Garajdagi avtomobilga mos qismlar: moslik (fitment) yozuvi bor va marka/model/yil to'g'ri keladi."""
    if not make_id:
        return qs
    cond = Q(fitments__make_id=make_id)
    if model_id:
        cond &= Q(fitments__model_id=model_id) | Q(fitments__model__isnull=True)
    if year:
        cond &= Q(fitments__year_from__isnull=True) | Q(fitments__year_from__lte=year)
        cond &= Q(fitments__year_to__isnull=True) | Q(fitments__year_to__gte=year)
    return qs.filter(cond).distinct()


def search_parts(query: str, qs: QuerySet | None = None) -> QuerySet:
    """Qism raqami (tozalangan) yoki nomi bo'yicha qidiruv. Raqam bo'yicha aniq mos keluvchilar oldin."""
    qs = qs if qs is not None else Part.objects.all()
    query = (query or "").strip()
    if not query:
        return qs.none()
    clean = clean_part_number(query)
    cond = Q()
    if len(clean) >= 3:
        cond |= Q(number_clean__startswith=clean) | Q(number_clean__contains=clean)
    for field in name_field_lookup():
        cond |= Q(**{f"{field}__icontains": query})
    cond |= Q(brand__name__iexact=query)
    category_ids = matched_category_ids(query)
    if category_ids:
        # "balon" → Shinalar guruhidagi barcha qismlar; "kolodka" → Tormoz kolodkalari
        cond |= Q(category_id__in=category_ids)
    return qs.filter(cond).distinct()


def find_by_number(number: str) -> list[Part]:
    """Qism raqami bo'yicha aniq qidiruv + shu qismlarning analoglari."""
    clean = clean_part_number(number)
    if len(clean) < 3:
        return []
    exact = list(Part.objects.filter(number_clean=clean).select_related("brand"))
    if not exact:
        return []
    ids = [p.id for p in exact]
    analog_ids = set(
        PartCross.objects.filter(part_id__in=ids).values_list("analog_id", flat=True)
    ) | set(PartCross.objects.filter(analog_id__in=ids).values_list("part_id", flat=True))
    analog_ids -= set(ids)
    analogs = list(Part.objects.filter(id__in=analog_ids).select_related("brand"))
    return exact + analogs


def link_analogs(part: Part, analog: Part, source=PartCross.Source.MANUAL, confidence=PartCross.Confidence.PROBABLE):
    """Ikki qismni analog sifatida bog'laydi (agar hali bog'lanmagan bo'lsa)."""
    if part.pk == analog.pk:
        return None
    exists = PartCross.objects.filter(Q(part=part, analog=analog) | Q(part=analog, analog=part)).first()
    if exists:
        return exists
    return PartCross.objects.create(part=part, analog=analog, source=source, confidence=confidence)


# --- Kategoriyalar bo'yicha qidiruv (nomlar 4 tilda + kalit so'zlar) ------------------------------------

CATEGORY_INDEX_KEY = "catalog:category-search-index:v1"
CATEGORY_INDEX_TTL = 60 * 60
CATEGORY_LANGS = ("uz", "uz_cyrl", "ru", "en")
# Ma'nosiz bog'lovchilar (lotinga o'girilgan holda)
_STOP_TOKENS = {"va", "bilan", "uchun", "yoki", "i", "ili", "dlya", "na", "s", "v", "and", "or", "for", "the", "of",
                "with", "a"}
# O'zbekcha qo'shimchalar (uzunidan qisqasiga) — "kolodkasi" va "kolodkalari" bir xil o'zak "kolodka"
_UZ_SUFFIXES = ("larining", "larini", "lariga", "laridan", "larida", "lari", "lar", "ning", "dan", "ga", "ni",
                "si", "i")
_FRAGMENT_SPLIT = re.compile(r"[(),:;/]")


def fold_text(text: str) -> str:
    """Taqqoslash uchun: kichik harf, kirill → lotin, tutuq belgilarisiz, faqat harf/raqam va bo'shliq."""
    from apps.assistant.normalize import fold_text as _fold

    return _fold(text or "")


def _tokens(folded: str) -> list[str]:
    return [t for t in folded.split() if t not in _STOP_TOKENS and (len(t) >= 2 or t.isdigit())]


def _stem(token: str) -> str:
    for suffix in _UZ_SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 3:
            return token[: -len(suffix)]
    return token


FUZZY_RATIO = 0.84


@lru_cache(maxsize=100_000)
def _token_quality(query_token: str, term_token: str) -> int:
    """2 — aniq (yoki o'zagi bir xil), 1 — taxminiy (boshlanishi, xato yozilish), 0 — mos emas."""
    if query_token == term_token:
        return 2
    qs, ts = _stem(query_token), _stem(term_token)
    if qs == ts and len(qs) >= 3:
        return 2
    short, long = sorted((qs, ts), key=len)
    if len(short) >= 5 and long.startswith(short):
        return 1
    if len(query_token) >= 4 and term_token.startswith(query_token):
        return 1  # yozish davomida: "amort" → "amortizator"
    if len(short) >= 5 and 2 * len(short) / (len(short) + len(long)) >= FUZZY_RATIO:
        matcher = SequenceMatcher(None, qs, ts)
        if matcher.real_quick_ratio() >= FUZZY_RATIO and matcher.quick_ratio() >= FUZZY_RATIO \
                and matcher.ratio() >= FUZZY_RATIO:
            return 1
    return 0


def _terms_for(row: dict) -> list[tuple[str, ...]]:
    """Kategoriya uchun qidiruv atamalari (har biri — so'zlar korteji)."""
    raw: list[str] = []
    for lang in CATEGORY_LANGS:
        name = row.get(f"name_{lang}") or ""
        raw.append(name)
        raw.extend(_FRAGMENT_SPLIT.split(name))  # "Svechalar (shamlar)" → "Svechalar", "shamlar"
        raw.extend((row.get(f"keywords_{lang}") or "").split(","))
    terms: list[tuple[str, ...]] = []
    for value in raw:
        tokens = tuple(_tokens(fold_text(value)))
        if tokens and tokens not in terms:
            terms.append(tokens)
    return terms


def category_search_index() -> list[tuple[int, int, list[tuple[str, ...]]]]:
    """[(id, level, [atamalar])] — faol kategoriyalar. Keshda; kategoriya o'zgarsa signal tozalaydi."""
    index = cache.get(CATEGORY_INDEX_KEY)
    if index is not None:
        return index
    fields = [f"{base}_{lang}" for base in ("name", "keywords") for lang in CATEGORY_LANGS]
    index = [
        (row["pk"], row["level"], _terms_for(row))
        for row in Category.objects.filter(is_active=True).values("pk", "level", *fields)
    ]
    cache.set(CATEGORY_INDEX_KEY, index, CATEGORY_INDEX_TTL)
    return index


def clear_category_search_index() -> None:
    cache.delete(CATEGORY_INDEX_KEY)


# --- Sahifa bo'laklari keshi ({% cache %}): kategoriya yoki qism o'zgarsa versiya almashadi ---------------

CATALOG_VERSION_KEY = "catalog:version"


def bump_catalog_version() -> str:
    version = uuid.uuid4().hex[:12]
    cache.set(CATALOG_VERSION_KEY, version, None)
    return version


def catalog_version() -> str:
    return cache.get(CATALOG_VERSION_KEY) or bump_catalog_version()


def _score_term(query_tokens: list[str], query_folded: str, term: tuple[str, ...]) -> tuple[bool, int, int]:
    """(kuchlimi, qamrab olingan so'rov so'zlari soni, ball). Kuchli moslik — atamaning BARCHA so'zlari so'rovda bor."""
    best_for_term = []
    for t in term:
        quality = max((_token_quality(q, t) for q in query_tokens), default=0)
        if not quality:
            break
        best_for_term.append(quality)
    else:
        covered = sum(1 for q in query_tokens if any(_token_quality(q, t) for t in term))
        score = 30 + 10 * sum(best_for_term) + 5 * len(term) + (50 if " ".join(term) == query_folded else 0)
        return True, covered, score
    # Zaif moslik: so'rovning barcha so'zlari atamada bor ("tormoz" → "Tormoz disklari")
    qualities = [max((_token_quality(q, t) for t in term), default=0) for q in query_tokens]
    if qualities and all(qualities):
        return False, len(query_tokens), 5 * sum(qualities)
    return False, 0, 0


def _ranked_categories(query: str) -> list[tuple[int, int, int, bool]]:
    """[(id, ball, qamrov, kuchli)] — ball bo'yicha kamayish tartibida."""
    query_folded = fold_text(query)
    query_tokens = _tokens(query_folded)
    if not query_tokens or len(query_folded.replace(" ", "")) < 3:
        return []
    query_folded = " ".join(query_tokens)
    ranked = []
    for pk, level, terms in category_search_index():
        best = (0, 0, False)
        for term in terms:
            strong, covered, score = _score_term(query_tokens, query_folded, term)
            if (strong, covered, score) > (best[2], best[0], best[1]):
                best = (covered, score, strong)
        if best[1]:
            ranked.append((pk, best[1], best[0], best[2], level))
    ranked.sort(key=lambda r: (not r[3], -r[2], -r[1], r[4]))
    return [(pk, score, covered, strong) for pk, score, covered, strong, _level in ranked]


# Kuchli mosliklardan eng yaxshisiga nisbatan shu ulushdan past ballilar tashlanadi
# ("balon" → Shinalar; "balonnik" (kalit) kabi tasodifiy boshlanish mosliklari emas)
RELATIVE_SCORE = 0.6


def _best_matches(query: str) -> list[tuple[int, int, int, bool]]:
    """Kuchli mosliklardan: so'rovning eng ko'p so'zini qamraganlari va balli eng yaxshisiga yaqinlari.
    Zaif mosliklar ("zapchast" → "Tirkama qismlari") ishlatilmaydi — noto'g'ri taklif bermaslik uchun."""
    strong = [r for r in _ranked_categories(query) if r[3]]
    if not strong:
        return []
    top_cover = max(r[2] for r in strong)
    pool = [r for r in strong if r[2] == top_cover]
    best = max(r[1] for r in pool)
    return [r for r in pool if r[1] >= best * RELATIVE_SCORE]


def match_categories(query: str, limit: int = 3) -> list[Category]:
    """"Balki siz X kategoriyasini qidiryapsiz?" taklifi uchun eng mos kategoriyalar (faol)."""
    chosen = _best_matches(query)[:limit]
    if not chosen:
        return []
    by_id = Category.objects.select_related("parent__parent").in_bulk([r[0] for r in chosen])
    return [by_id[r[0]] for r in chosen if r[0] in by_id]


def matched_category_ids(query: str) -> set[int]:
    """Qidiruv uchun: eng aniq mos kelgan kategoriyalar va ularning barcha ichki kategoriyalari id lari.

    Faqat kuchli mosliklar (kategoriya nomi/kalit so'zi to'liq so'rovda bor); ulardan so'rovning eng ko'p
    so'zini qamraganlari olinadi ("tormoz kolodkasi" → faqat "Tormoz kolodkalari", butun "Tormoz tizimi" emas)."""
    best = _best_matches(query)
    if not best:
        return set()
    ids: set[int] = set()
    for category in Category.objects.filter(pk__in=[r[0] for r in best]):
        ids |= category.descendant_ids()
    return ids
