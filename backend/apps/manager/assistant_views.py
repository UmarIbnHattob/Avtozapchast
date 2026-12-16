"""Menejer paneli: AI yordamchi (yetkazib beruvchi xabarini ajratish, katalogdan taklif, AI xarajati).

Hech bir ko'rinish hech narsani saqlamaydi: nomzod tanlansa, variant shakli brauzerda to'ldiriladi va menejer
uni odatdagidek tekshirib saqlaydi.
"""

import json
import re

from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.assistant import services as assistant
from apps.assistant.models import AITask, AIUsage
from apps.assistant.normalize import catalog_suggestions
from apps.inquiries.models import InquiryItem, Quote
from apps.suppliers.models import Country

from .permissions import admin_required, staff_required

PREFIX_RE = re.compile(r"q\d{0,12}")


def _prefix(request, item) -> str:
    prefix = (request.POST.get("prefix") or request.GET.get("prefix") or "").strip()
    return prefix if PREFIX_RE.fullmatch(prefix) else f"q{item.pk}"


def _item(pk):
    return get_object_or_404(
        InquiryItem.objects.select_related("inquiry", "inquiry__customer"), pk=pk
    )


def _known_values(inquiry) -> list[str]:
    """So'rov egasining ma'lum shaxsiy qiymatlari — AI'ga ketadigan har qanday matndan o'chiriladi."""
    customer = inquiry.customer
    values = [getattr(customer, "name", ""), getattr(customer, "phone", ""), inquiry.vin or ""]
    for attr in ("telegram_username", "instagram_username"):
        username = (getattr(customer, attr, "") or "").strip().lstrip("@")
        if username:
            values.append("@" + username)
    return [value for value in values if value]


def _ai_error_label(code: str) -> str:
    labels = {
        "personal_data": _("personal data was found in the text, so it was not sent to AI"),
        "budget": _("the monthly AI budget is used up"),
        "daily_limit": _("the daily AI limit is reached"),
        "timeout": _("the AI service did not answer in time"),
        "rate_limited": _("the AI service is busy (limit)"),
        "invalid": _("the AI answer failed the check"),
        "bad_response": _("the AI answer failed the check"),
    }
    return labels.get(code, _("the AI service is unavailable"))


def _scrubbed_labels(kinds) -> list[str]:
    labels = {
        "phone": _("phone"), "email": _("email"), "username": _("Telegram username"), "link": _("link"),
        "card": _("card number"), "vin": _("VIN"), "name": _("name"),
    }
    return [labels.get(kind, kind) for kind in kinds]


def _decimal_text(value) -> str:
    return format(value.normalize(), "f") if value is not None else ""


@staff_required
@require_POST
def assistant_parse(request, item_pk):
    """HTMX: joylangan yetkazib beruvchi xabari → nomzodlar ro'yxati (tanlansa shakl to'ldiriladi)."""
    item = _item(item_pk)
    prefix = _prefix(request, item)
    text = (request.POST.get("text") or "").strip()
    context = {"prefix": prefix, "item": item}
    if not text:
        context["error"] = _("Paste the supplier message first.")
        return render(request, "manager/partials/assistant_candidates.html", context)
    outcome = assistant.parse_message(text, known_values=_known_values(item.inquiry))
    kinds = dict(Quote.Kind.choices)
    countries = dict(Country.choices)
    rows = []
    for cand in outcome.candidates:
        rows.append({
            "c": cand,
            "price": _decimal_text(cand.price),
            "kind_label": kinds.get(cand.kind, ""),
            "country_label": countries.get(cand.country, ""),
            "percent": int(round(cand.overall * 100)),
            "level": cand.confidence_level,
            "fill": json.dumps(cand.form_values(prefix), ensure_ascii=False),
        })
    context.update({
        "rows": rows,
        "source": outcome.source,
        "ai_error": _ai_error_label(outcome.ai_error) if outcome.ai_error else "",
        "scrubbed": _scrubbed_labels(outcome.scrubbed),
        "truncated": outcome.truncated,
    })
    return render(request, "manager/partials/assistant_candidates.html", context)


@staff_required
@require_GET
def assistant_catalog(request, item_pk):
    """HTMX: mijoz yozgan qism nomi bo'yicha katalogdan mos qismlar (sinonimlar va kirill↔lotin bilan)."""
    item = _item(item_pk)
    prefix = _prefix(request, item)
    query = (request.GET.get("q") or "").strip()[:200] or " ".join(filter(None, [item.name, item.part_number]))
    normalized = assistant.normalize_description(query, allow_ai=True, known_values=_known_values(item.inquiry))
    normalized, parts = catalog_suggestions(query, normalized=normalized)
    rows = []
    for part in parts:
        values = {f"{prefix}-brand_name": part.brand.name, f"{prefix}-part_number": part.number}
        values[f"{prefix}-kind"] = Quote.Kind.ORIGINAL if part.brand.is_original else Quote.Kind.ANALOG
        rows.append({"part": part, "fill": json.dumps(values, ensure_ascii=False)})
    return render(request, "manager/partials/assistant_catalog.html", {
        "prefix": prefix, "item": item, "query": query, "normalized": normalized, "rows": rows,
    })


@admin_required
def assistant_usage(request):
    """Ega va adminlar uchun: AI holati, shu oydagi chaqiruvlar va xarajat."""
    today = timezone.localdate()
    month = AIUsage.objects.filter(date__gte=today.replace(day=1), date__lte=today)
    task_labels = dict(AITask.choices)
    by_task = [
        {**row, "label": task_labels.get(row["task"], row["task"])}
        for row in month.values("task").annotate(
            calls=Count("id"), failed=Count("id", filter=Q(success=False)), cost=Sum("estimated_cost_usd"),
        ).order_by("task")
    ]
    return render(request, "manager/assistant_usage.html", {
        "ai": assistant.ai_status(),
        "by_task": by_task,
        "calls": list(month.order_by("-created_at")[:100]),
        "nav": "more",
    })
