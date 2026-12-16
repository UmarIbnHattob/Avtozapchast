"""AI yordamchi servislari: qoidalar → (kerak bo'lsa) kesh → byudjet → AI → tekshiruv → menejer.

Qoidalar doim ishlaydi va bepul. AI faqat: `AI_ENABLED=1` + manzil/kalit/model berilgan + qoidalar natijasi
ishonchsiz bo'lsa chaqiriladi. Har qanday xato, timeout, 429, byudjet yoki kunlik limit tugashi — jimgina qoidalar
natijasiga qaytiladi. AI'ga faqat shaxsiy ma'lumotdan tozalangan matn yuboriladi. Hech narsa avtomatik saqlanmaydi.
"""

import hashlib
import logging
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from django.core.cache import cache
from django.db.models import Count, Sum
from django.utils import timezone

from apps.core.utils import clean_part_number

from .conf import AIConfig, get_config
from .models import AITask, AIUsage
from .normalize import PART_SYNONYMS, NormalizedQuery, normalize_part_description
from .parser import (
    MAX_CANDIDATES, BrandIndex, Candidate, default_brand_index, needs_ai, parse_supplier_message,
)
from .providers import OpenAICompatibleClient, ProviderError
from .scrub import find_personal_data, scrub_personal_data

logger = logging.getLogger(__name__)

MAX_TEXT_LENGTH = 4000
PROMPT_VERSION = "2026-12-v1"
AI_FIELD_CONFIDENCE = 0.8
KINDS = ("original", "analog", "used")


class AIUnavailable(Exception):
    """AI ishlatilmadi (o'chiq, byudjet, limit, provayder xatosi, noto'g'ri javob)."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


# --- Prompt va sxemalar (qisqa va o'zgarmas — provayder keshi uchun ham foydali) -------------------

SUPPLIER_SYSTEM_PROMPT = (
    "You extract auto-part price offers from a supplier message (Russian, English, Uzbek or mixed). "
    "Return only JSON that matches the schema: {\"items\": [...]}, one item per part number. "
    "Rules: copy part_number exactly as written in the message, never invent or complete numbers; "
    "price is the number for 1 piece as written, no currency conversion; "
    "currency is one of USD, AED, CNY, RUB, EUR, KRW, JPY, UZS or null; "
    "lead_time_min and lead_time_max are days (weeks x 7); "
    "condition is original (OEM, genuine), analog (aftermarket) or used (contract, б/у) or null; "
    "country is one of AE, CN, RU, KR, JP, DE, TR, US or null; note is at most 80 characters or null. "
    "Use null for anything not stated. Placeholders like [phone] are removed data: ignore them."
)

_NULLABLE_STR = {"type": ["string", "null"]}
_NULLABLE_INT = {"type": ["integer", "null"]}
SUPPLIER_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["items"],
    "properties": {
        "items": {
            "type": "array",
            "maxItems": MAX_CANDIDATES,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "part_number", "brand", "price", "currency", "quantity", "lead_time_min", "lead_time_max",
                    "condition", "country", "note",
                ],
                "properties": {
                    "part_number": _NULLABLE_STR,
                    "brand": _NULLABLE_STR,
                    "price": {"type": ["number", "null"]},
                    "currency": {"type": ["string", "null"],
                                 "enum": ["USD", "AED", "CNY", "RUB", "EUR", "KRW", "JPY", "UZS", None]},
                    "quantity": _NULLABLE_INT,
                    "lead_time_min": _NULLABLE_INT,
                    "lead_time_max": _NULLABLE_INT,
                    "condition": {"type": ["string", "null"], "enum": ["original", "analog", "used", None]},
                    "country": {"type": ["string", "null"],
                                "enum": ["AE", "CN", "RU", "KR", "JP", "DE", "TR", "US", None]},
                    "note": _NULLABLE_STR,
                },
            },
        }
    },
}

NORMALIZE_SYSTEM_PROMPT = (
    "You normalize a customer's auto-part description (Uzbek Latin/Cyrillic, Russian, English, with typos). "
    "Return only JSON: {\"concepts\": [...], \"terms\": [...]}. concepts: keys from this list that match the "
    "described part: " + ", ".join(PART_SYNONYMS) + ". terms: up to 5 short search terms (part names in "
    "Russian or English), no car models, no personal data. Empty lists if unsure."
)
NORMALIZE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["concepts", "terms"],
    "properties": {
        "concepts": {"type": "array", "maxItems": 5, "items": {"type": "string"}},
        "terms": {"type": "array", "maxItems": 5, "items": {"type": "string"}},
    },
}


# --- Xarajat va limitlar -----------------------------------------------------------------------


def month_usage(today=None) -> dict:
    today = today or timezone.localdate()
    totals = AIUsage.objects.filter(date__gte=today.replace(day=1), date__lte=today).aggregate(
        cost=Sum("estimated_cost_usd"), calls=Count("id"), input_tokens=Sum("input_tokens"),
        output_tokens=Sum("output_tokens"),
    )
    return {
        "cost": totals["cost"] or Decimal(0),
        "calls": totals["calls"] or 0,
        "input_tokens": totals["input_tokens"] or 0,
        "output_tokens": totals["output_tokens"] or 0,
    }


def budget_exceeded(config: AIConfig, spent: Decimal | None = None) -> bool:
    """Oylik byudjet tugaganmi. Byudjet 0 va narxlar 0 (bepul provayder) — chegara yo'q deb hisoblanadi."""
    if config.monthly_budget_usd == 0 and not config.has_prices:
        return False
    spent = month_usage()["cost"] if spent is None else spent
    return spent >= config.monthly_budget_usd


def daily_limit_reached(config: AIConfig) -> bool:
    if not config.daily_limit:
        return False
    return AIUsage.objects.filter(date=timezone.localdate()).count() >= config.daily_limit


def ai_status() -> dict:
    """Sozlamalar sahifasi uchun: holat, model, byudjet va shu oydagi xarajat."""
    config = get_config()
    usage = month_usage()
    budget = config.monthly_budget_usd
    return {
        "enabled": config.enabled,
        "configured": config.is_configured,
        "provider": config.provider,
        "model": config.model,
        "budget": budget,
        "spent": usage["cost"],
        "calls": usage["calls"],
        "input_tokens": usage["input_tokens"],
        "output_tokens": usage["output_tokens"],
        "remaining": max(budget - usage["cost"], Decimal(0)),
        "budget_exceeded": config.is_configured and budget_exceeded(config, usage["cost"]),
        "has_prices": config.has_prices,
        "price_input_per_m": config.price_input_per_m,
        "price_output_per_m": config.price_output_per_m,
        "daily_limit": config.daily_limit,
        "today_calls": AIUsage.objects.filter(date=timezone.localdate()).count(),
        "percent": int(min(usage["cost"] / budget * 100, 100)) if budget else 0,
    }


# --- Umumiy AI chaqiruvi -----------------------------------------------------------------------


def cache_key(task: str, text: str, config: AIConfig) -> str:
    normalized = " ".join((text or "").split()).lower()
    raw = "|".join([config.provider, config.model, PROMPT_VERSION, task, normalized])
    return "assistant:ai:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _cache_get(key):
    try:
        return cache.get(key)
    except Exception:  # noqa: BLE001 — Redis ishlamasa ham AI'siz davom etamiz
        logger.warning("assistant cache get failed", exc_info=True)
        return None


def _cache_set(key, value, timeout):
    try:
        cache.set(key, value, timeout)
    except Exception:  # noqa: BLE001
        logger.warning("assistant cache set failed", exc_info=True)


def _log_usage(config: AIConfig, task: str, *, success: bool, input_tokens=0, output_tokens=0, latency_ms=0,
               model="", error="") -> AIUsage:
    return AIUsage.objects.create(
        task=task,
        provider=config.provider[:100],
        model=(model or config.model)[:100],
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        estimated_cost_usd=config.estimate_cost(input_tokens, output_tokens),
        success=success,
        latency_ms=latency_ms,
        error=error[:200],
    )


def run_ai_task(task: str, system: str, text: str, schema: dict, validate, config: AIConfig | None = None,
                *, max_tokens: int = 600, known_values=()):
    """Kesh → limitlar → provayder → tekshiruv → jurnal → kesh. Qaytaradi: (tekshirilgan natija, keshdanmi).

    `validate(data)` — tekshirilgan natija yoki None (noto'g'ri javob). Natija keshda JSON ko'rinishida saqlanadi.
    Xatoda `AIUnavailable(code)` ko'tariladi; sarflangan tokenlar baribir jurnalga yoziladi (byudjet uchun).
    Oxirgi himoya: yuboriladigan matnda (mijozning ma'lum qiymatlari `known_values` yoki umumiy andozalar
    bo'yicha) shaxsiy ma'lumot qolgan bo'lsa — provayder chaqirilmaydi (`AIUnavailable("personal_data")`).
    """
    config = config or get_config()
    if not config.is_configured:
        raise AIUnavailable("disabled")
    leaked = find_personal_data(text, known_values)
    if leaked:
        logger.warning("assistant AI call refused: personal data left in the text (%s)", ", ".join(leaked))
        raise AIUnavailable("personal_data")
    key = cache_key(task, text, config)
    cached = _cache_get(key)
    if cached is not None:
        result = validate(cached)
        if result is not None:
            return result, True
    if budget_exceeded(config):
        raise AIUnavailable("budget")
    if daily_limit_reached(config):
        raise AIUnavailable("daily_limit")
    client = OpenAICompatibleClient(config.base_url, config.api_key, config.model, timeout=config.timeout)
    try:
        response = client.chat_json(system, text, schema, schema_name=task, max_tokens=max_tokens)
    except ProviderError as exc:
        _log_usage(config, task, success=False, input_tokens=exc.input_tokens, output_tokens=exc.output_tokens,
                   latency_ms=exc.latency_ms, error=f"{exc.code}: {exc}")
        raise AIUnavailable(exc.code) from exc
    result = validate(response.data)
    if result is None:
        _log_usage(config, task, success=False, input_tokens=response.input_tokens,
                   output_tokens=response.output_tokens, latency_ms=response.latency_ms, model=response.model,
                   error="invalid: response failed validation")
        raise AIUnavailable("invalid")
    _log_usage(config, task, success=True, input_tokens=response.input_tokens,
               output_tokens=response.output_tokens, latency_ms=response.latency_ms, model=response.model)
    if config.cache_days:
        _cache_set(key, response.data, config.cache_days * 86400)
    return result, False


# --- 1-vazifa: yetkazib beruvchi xabari --------------------------------------------------------


@dataclass
class ParseOutcome:
    candidates: list[Candidate]
    source: str = "rules"  # rules / ai / cache
    ai_error: str = ""  # AI urinildi, lekin ishlatilmadi (kod)
    scrubbed: list[str] = field(default_factory=list)  # matndan olib tashlangan shaxsiy ma'lumot turlari
    truncated: bool = False


def _number(value) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        value = str(value)
    if not isinstance(value, str):
        return None
    try:
        number = Decimal(value.strip().replace(" ", "").replace(",", "."))
    except InvalidOperation:
        return None
    if not number.is_finite() or number <= 0 or number >= Decimal(1_000_000_000):
        return None
    return number


def _small_int(value, low=1, high=365) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int) or not low <= value <= high:
        return None
    return value


def validate_supplier_items(data, source_text: str, index: BrandIndex | None = None) -> list[Candidate] | None:
    """AI javobini qat'iy tekshirish. Tuzilma noto'g'ri bo'lsa — None. Qism raqami asl matnda bo'lmasa — raqam
    tashlab yuboriladi va nomzod "shubhali" deb belgilanadi (AI raqam "o'ylab topmasligi" uchun)."""
    from apps.suppliers.models import Country, Currency

    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        return None
    index = index or default_brand_index()
    text_clean = clean_part_number(source_text)
    result = []
    for item in data["items"][:MAX_CANDIDATES]:
        if not isinstance(item, dict):
            continue
        cand = Candidate(source="AI")
        conf = cand.confidence
        number = item.get("part_number")
        if isinstance(number, str) and number.strip():
            number = " ".join(number.split())[:64]
            clean = clean_part_number(number)
            if len(clean) >= 4 and clean in text_clean:
                cand.part_number, cand.part_number_clean = number, clean
                conf["part_number"] = AI_FIELD_CONFIDENCE
            else:
                cand.suspicious = True
        price = _number(item.get("price"))
        if price is not None:
            cand.price = price
            conf["price"] = AI_FIELD_CONFIDENCE
        elif item.get("price") is not None:
            cand.suspicious = True
        currency = item.get("currency")
        if isinstance(currency, str) and currency.upper() in Currency.values:
            cand.currency = currency.upper()
        brand = item.get("brand")
        if isinstance(brand, str) and brand.strip():
            brand = " ".join(brand.split())[:60]
            found = index.find(brand)
            cand.brand = found[0][2] if found else brand
            conf["brand"] = AI_FIELD_CONFIDENCE
        cand.quantity = _small_int(item.get("quantity"), 1, 999)
        lo, hi = _small_int(item.get("lead_time_min")), _small_int(item.get("lead_time_max"))
        if lo or hi:
            lo, hi = sorted((lo or hi, hi or lo))
            cand.lead_time_min, cand.lead_time_max = lo, hi
            conf["lead_time"] = AI_FIELD_CONFIDENCE
        condition = item.get("condition")
        if condition in KINDS:
            cand.kind = condition
            conf["kind"] = AI_FIELD_CONFIDENCE
        country = item.get("country")
        if isinstance(country, str) and country.upper() in Country.values:
            cand.country = country.upper()
        note = item.get("note")
        if isinstance(note, str) and note.strip():
            cand.notes.append(" ".join(note.split())[:120])
        if cand.part_number or cand.price is not None:
            result.append(cand)
    return result


def _merge(ai: list[Candidate], rules: list[Candidate]) -> list[Candidate]:
    """AI nomzodlari asosiy; AI bo'sh qoldirgan maydonlar shu raqamli qoida nomzodidan to'ldiriladi."""
    by_number = {c.part_number_clean: c for c in rules if c.part_number_clean}
    for cand in ai:
        rule = by_number.get(cand.part_number_clean)
        if rule is None:
            continue
        for name in ("brand", "currency", "kind", "country"):
            if not getattr(cand, name) and getattr(rule, name):
                setattr(cand, name, getattr(rule, name))
        if cand.price is None and rule.price is not None:
            cand.price = rule.price
            cand.confidence["price"] = rule.confidence.get("price", 0)
        if not cand.lead_time_min and rule.lead_time_min:
            cand.lead_time_min, cand.lead_time_max = rule.lead_time_min, rule.lead_time_max
            cand.confidence["lead_time"] = rule.confidence.get("lead_time", 0)
        cand.source = rule.source
    return ai


def _enrich_from_catalog(candidates: list[Candidate], index: BrandIndex) -> None:
    """Brend yozilmagan bo'lsa — katalogda shu raqam bitta brend bilan bo'lsa, o'sha brend (past ishonch)."""
    from apps.catalog.models import Part

    numbers = [c.part_number_clean for c in candidates if c.part_number_clean and not c.brand]
    if not numbers:
        return
    brands: dict[str, set] = {}
    for number, brand, is_original in Part.objects.filter(number_clean__in=numbers).values_list(
        "number_clean", "brand__name", "brand__is_original"
    ):
        brands.setdefault(number, set()).add((brand, is_original))
    for cand in candidates:
        found = brands.get(cand.part_number_clean)
        if cand.brand or not found or len(found) != 1:
            continue
        (brand, is_original), = found
        cand.brand = brand
        cand.confidence["brand"] = 0.7
        if not cand.kind:
            cand.kind = "original" if is_original else "analog"
            cand.confidence["kind"] = 0.5


def parse_message(text: str, known_values=(), allow_ai: bool = True) -> ParseOutcome:
    """Menejer joylagan yetkazib beruvchi xabari → nomzodlar. Hech narsa saqlanmaydi."""
    text = text or ""
    truncated = len(text) > MAX_TEXT_LENGTH
    text = text[:MAX_TEXT_LENGTH]
    scrubbed_text, scrubbed = scrub_personal_data(text, known_values)
    index = default_brand_index()
    candidates = parse_supplier_message(scrubbed_text, index)
    _enrich_from_catalog(candidates, index)
    outcome = ParseOutcome(candidates=candidates, scrubbed=scrubbed, truncated=truncated)
    if not allow_ai or not needs_ai(candidates):
        return outcome
    config = get_config()
    if not config.is_configured:
        return outcome
    try:
        ai_candidates, from_cache = run_ai_task(
            AITask.SUPPLIER_PARSE, SUPPLIER_SYSTEM_PROMPT, scrubbed_text, SUPPLIER_SCHEMA,
            lambda data: validate_supplier_items(data, scrubbed_text, index) or None,
            config,
            known_values=known_values,
        )
    except AIUnavailable as exc:
        outcome.ai_error = exc.code
        return outcome
    except Exception:  # noqa: BLE001 — AI hech qachon menejer ishini to'xtatmasin
        logger.exception("assistant AI parse failed")
        outcome.ai_error = "error"
        return outcome
    _enrich_from_catalog(ai_candidates, index)
    outcome.candidates = _merge(ai_candidates, candidates)
    outcome.source = "cache" if from_cache else "ai"
    return outcome


# --- 2-vazifa: mijoz yozgan qism nomini normallashtirish ---------------------------------------


def _validate_normalize(data):
    if not isinstance(data, dict):
        return None
    concepts, terms = data.get("concepts"), data.get("terms")
    if not isinstance(concepts, list) or not isinstance(terms, list):
        return None
    keys = [c for c in concepts if isinstance(c, str) and c in PART_SYNONYMS][:5]
    clean_terms = []
    for term in terms[:5]:
        if isinstance(term, str):
            term = " ".join(term.split())[:40]
            if len(term) >= 3 and not any(ch.isdigit() for ch in term) and term not in clean_terms:
                clean_terms.append(term)
    return {"concepts": keys, "terms": clean_terms}


def normalize_description(text: str, allow_ai: bool = False, known_values=()) -> NormalizedQuery:
    """Qoidalar (doim) + ixtiyoriy AI (faqat qoidalar hech narsa topmasa va AI yoqilgan bo'lsa).

    `known_values` — so'rov egasining ma'lum qiymatlari (ism, telefon, VIN): AI'ga ketadigan matndan o'chiriladi."""
    scrubbed_text, _found = scrub_personal_data((text or "")[:500], known_values)
    result = normalize_part_description(scrubbed_text)
    if not allow_ai or result.concepts or not scrubbed_text.strip():
        return result
    config = get_config()
    if not config.is_configured:
        return result
    try:
        data, _cached = run_ai_task(
            AITask.PART_NORMALIZE, NORMALIZE_SYSTEM_PROMPT, scrubbed_text, NORMALIZE_SCHEMA, _validate_normalize,
            config, max_tokens=150, known_values=known_values,
        )
    except Exception:  # noqa: BLE001
        return result
    for key in data["concepts"]:
        entry = PART_SYNONYMS[key]
        result.concepts.append({"key": key, "uz": entry["uz"], "ru": entry["ru"], "en": entry["en"]})
        for value in (entry["uz"], entry["ru"], entry["en"]):
            if value not in result.search_terms:
                result.search_terms.append(value)
    for term in data["terms"]:
        if term not in result.search_terms:
            result.search_terms.append(term)
    return result
