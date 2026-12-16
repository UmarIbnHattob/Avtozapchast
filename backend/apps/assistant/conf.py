"""AI sozlamalari — faqat muhit o'zgaruvchilari (`.env`) orqali. Kalitlar kodda yoki bazada saqlanmaydi.

O'qish tartibi: avval Django `settings` dagi shu nomli atribut (testlarda `settings.AI_ENABLED = True` kabi),
bo'lmasa `os.environ` (settings.py `.env` faylini `os.environ` ga yuklaydi). Standart holatda AI o'chiq.

Kalitlar:
    AI_ENABLED=0                     # 1 / true / yes / on — yoqish
    AI_BASE_URL=https://api.openai.com/v1
    AI_API_KEY=...
    AI_MODEL=gpt-6-luna
    AI_TIMEOUT=15                    # soniya
    AI_MONTHLY_BUDGET_USD=5          # oylik chegara; oshsa AI chaqirilmaydi
    AI_DAILY_LIMIT=300               # kunlik chaqiruvlar soni (xato yoki sikldan himoya)
    AI_PRICE_INPUT_PER_M=0.10        # 1M kirish token narxi, USD (xarajat hisobi uchun)
    AI_PRICE_OUTPUT_PER_M=0.50       # 1M chiqish token narxi, USD
    AI_CACHE_DAYS=30                 # bir xil matn uchun natija keshi
"""

import os
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse

from django.conf import settings

TRUE_VALUES = {"1", "true", "yes", "on", "y"}

DEFAULTS = {
    "AI_ENABLED": "0",
    "AI_BASE_URL": "",
    "AI_API_KEY": "",
    "AI_MODEL": "",
    "AI_TIMEOUT": "15",
    "AI_MONTHLY_BUDGET_USD": "5",
    "AI_DAILY_LIMIT": "300",
    "AI_PRICE_INPUT_PER_M": "0",
    "AI_PRICE_OUTPUT_PER_M": "0",
    "AI_CACHE_DAYS": "30",
}


def _raw(name: str) -> str:
    value = getattr(settings, name, None)
    if value is None:
        value = os.environ.get(name, DEFAULTS[name])
    return str(value).strip()


def _decimal(name: str) -> Decimal:
    try:
        value = Decimal(_raw(name) or DEFAULTS[name])
    except (InvalidOperation, ValueError):
        value = Decimal(DEFAULTS[name])
    return max(value, Decimal(0))


def _number(name: str, cast):
    try:
        value = cast(_raw(name) or DEFAULTS[name])
    except (TypeError, ValueError):
        value = cast(DEFAULTS[name])
    return max(value, cast(0))


@dataclass(frozen=True)
class AIConfig:
    enabled: bool
    base_url: str
    api_key: str
    model: str
    timeout: float
    monthly_budget_usd: Decimal
    daily_limit: int
    price_input_per_m: Decimal
    price_output_per_m: Decimal
    cache_days: int

    @property
    def is_configured(self) -> bool:
        """Yoqilgan va ulanish uchun hamma narsa bor (manzil, kalit, model)."""
        return self.enabled and bool(self.base_url and self.api_key and self.model)

    @property
    def provider(self) -> str:
        """Provayder nomi sifatida manzil hosti (masalan, api.openai.com). Kalit ko'rsatilmaydi."""
        return urlparse(self.base_url).hostname or ""

    @property
    def has_prices(self) -> bool:
        return bool(self.price_input_per_m or self.price_output_per_m)

    def estimate_cost(self, input_tokens: int, output_tokens: int) -> Decimal:
        cost = (Decimal(input_tokens) * self.price_input_per_m + Decimal(output_tokens) * self.price_output_per_m)
        return (cost / Decimal(1_000_000)).quantize(Decimal("0.000001"))


def get_config() -> AIConfig:
    """Har chaqiruvda qayta o'qiladi (arzon) — `.env` o'zgarsa qayta ishga tushirish yetarli, testlarda esa
    `settings` orqali almashtirish mumkin."""
    return AIConfig(
        enabled=_raw("AI_ENABLED").lower() in TRUE_VALUES,
        base_url=_raw("AI_BASE_URL").rstrip("/"),
        api_key=_raw("AI_API_KEY"),
        model=_raw("AI_MODEL"),
        timeout=_number("AI_TIMEOUT", float) or 15.0,
        monthly_budget_usd=_decimal("AI_MONTHLY_BUDGET_USD"),
        daily_limit=_number("AI_DAILY_LIMIT", int),
        price_input_per_m=_decimal("AI_PRICE_INPUT_PER_M"),
        price_output_per_m=_decimal("AI_PRICE_OUTPUT_PER_M"),
        cache_days=_number("AI_CACHE_DAYS", int),
    )
