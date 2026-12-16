"""Katalog qidiruvi va garaj bo'yicha filtr."""

from django.db.models import Q, QuerySet
from django.utils.translation import get_language

from apps.core.utils import clean_part_number

from .models import Part, PartCross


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
