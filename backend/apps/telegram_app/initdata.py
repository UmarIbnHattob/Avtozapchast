"""Telegram Mini App `initData` ni tekshirish (Telegram hujjati: "Validating data received via the Mini App").

    secret_key = HMAC_SHA256(key="WebAppData", msg=<bot_token>)
    hash       = hex(HMAC_SHA256(key=secret_key, msg=<data_check_string>))

`data_check_string` — `hash` dan boshqa barcha maydonlar, kalit bo'yicha alifbo tartibida, `key=value` ko'rinishida
"\n" bilan ulangan (qiymatlar URL-dekodlangan). `signature` maydoni (uchinchi tomon tekshiruvi uchun) ham satrga
kiradi — bot tokeni bilan tekshirishda faqat `hash` chiqarib tashlanadi.

Faqat server tekshirgan `initData` ga ishoniladi. Brauzerdagi `initDataUnsafe` hech qachon ishlatilmaydi.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass, field
from urllib.parse import parse_qsl

# initData odatda 1 KB atrofida; juda katta satr — suiiste'mol
MAX_INIT_DATA_LENGTH = 8192
# Telefon soati biroz oldinda bo'lishi mumkin: kelajakdagi auth_date uchun kichik chegara (soniya)
FUTURE_SKEW_SECONDS = 60


class InitDataError(ValueError):
    """initData qabul qilinmadi. `reason` — qisqa kod (log va testlar uchun, foydalanuvchiga ko'rsatilmaydi)."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass
class WebAppInitData:
    user_id: int
    auth_date: int
    language_code: str = ""
    first_name: str = ""
    username: str = ""
    start_param: str = ""
    user: dict = field(default_factory=dict)


def secret_key(bot_token: str) -> bytes:
    return hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()


def data_check_string(pairs: dict[str, str]) -> str:
    return "\n".join(f"{key}={pairs[key]}" for key in sorted(pairs) if key != "hash")


def sign(pairs: dict[str, str], bot_token: str) -> str:
    """`pairs` uchun to'g'ri `hash` (testlar va lokal sinov uchun ham ishlatiladi)."""
    return hmac.new(secret_key(bot_token), data_check_string(pairs).encode(), hashlib.sha256).hexdigest()


def validate_init_data(init_data: str, bot_token: str, max_age: int, now: float | None = None) -> WebAppInitData:
    """`Telegram.WebApp.initData` satrini tekshiradi. Xato bo'lsa `InitDataError`."""
    if not bot_token:
        raise InitDataError("no_token")
    if not init_data or not isinstance(init_data, str):
        raise InitDataError("empty")
    if len(init_data) > MAX_INIT_DATA_LENGTH:
        raise InitDataError("too_long")
    try:
        items = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True, max_num_fields=50)
    except ValueError as exc:
        raise InitDataError("malformed") from exc
    pairs: dict[str, str] = {}
    for key, value in items:
        if key in pairs:
            # Takroriy kalit — qaysi biri imzolanganini aniqlab bo'lmaydi
            raise InitDataError("duplicate_key")
        pairs[key] = value
    received_hash = pairs.get("hash", "")
    if not received_hash:
        raise InitDataError("missing_hash")
    expected = sign(pairs, bot_token)
    # Doimiy vaqtli taqqoslash (vaqt bo'yicha hujumga qarshi)
    if not hmac.compare_digest(expected.encode(), received_hash.lower().encode()):
        raise InitDataError("bad_hash")

    try:
        auth_date = int(pairs.get("auth_date", ""))
    except ValueError as exc:
        raise InitDataError("bad_auth_date") from exc
    now = time.time() if now is None else now
    if auth_date > now + FUTURE_SKEW_SECONDS:
        raise InitDataError("future")
    if max_age and now - auth_date > max_age:
        raise InitDataError("expired")

    try:
        user = json.loads(pairs.get("user") or "null")
    except ValueError as exc:
        raise InitDataError("bad_user") from exc
    if not isinstance(user, dict):
        raise InitDataError("no_user")
    user_id = user.get("id")
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        raise InitDataError("bad_user")
    if user.get("is_bot"):
        raise InitDataError("bot_user")
    return WebAppInitData(
        user_id=user_id,
        auth_date=auth_date,
        language_code=str(user.get("language_code") or "")[:16],
        first_name=str(user.get("first_name") or "")[:150],
        username=str(user.get("username") or "")[:64],
        start_param=str(pairs.get("start_param") or "")[:64],
        user=user,
    )
