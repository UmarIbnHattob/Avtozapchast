"""Mini App uchun umumiy yordamchilar: sessiya kalitlari, kontekstni aniqlash, til."""

from __future__ import annotations

import re
from urllib.parse import urlencode

from django.conf import settings
from django.core.cache import cache
from django.urls import reverse

# Sessiya kalitlari
SESSION_WEBAPP = "tg_webapp"  # sessiya Telegram Mini App ichida ochilgan (initData tekshirilgan)
SESSION_PENDING = "tg_pending"  # tasdiqlangan Telegram ID; mijoz hali bog'lanmagan (kontakt kutilmoqda)
SESSION_NEXT = "tg_next"  # kirgandan keyin qaytiladigan sahifa
SESSION_CONSENT = "tg_consent"  # Mini App'da maxfiylik siyosatiga rozilik belgilangan
SESSION_LANG_DONE = "tg_lang_done"  # boshlang'ich til bir marta tanlangan (keyin foydalanuvchi tanlovi hurmat qilinadi)

# Bot tanlangan tilni shu kalitda saqlaydi (bot/services.py: LANG_CACHE_KEY) — bir xil bo'lishi shart
BOT_LANG_CACHE_KEY = "bot:lang:{}"

_LANG_PREFIX = "|".join(
    re.escape(code) for code, _name in sorted(settings.LANGUAGES, key=lambda item: -len(item[0]))
)
# Xodimlar sahifalari: hech qachon iframe ichida ochilmaydi (clickjacking himoyasi)
STAFF_PATH_RE = re.compile(rf"^/(?:(?:{_LANG_PREFIX})/)?(?:manager|admin)(?:/|$)")
MINI_APP_PATH_RE = re.compile(rf"^/(?:(?:{_LANG_PREFIX})/)?tg(?:/|$)")


def is_staff_path(path: str) -> bool:
    return bool(STAFF_PATH_RE.match(path or ""))


def is_mini_app_path(path: str) -> bool:
    return bool(MINI_APP_PATH_RE.match(path or ""))


def is_mini_app(request) -> bool:
    """Sessiya Telegram Mini App ichida ochilganmi (server initData'ni tekshirgan)."""
    session = getattr(request, "session", None)
    return bool(session is not None and session.get(SESSION_WEBAPP))


def mini_app_login_url(next_url: str = "") -> str:
    """Mini App ichidagi kirish qadami (oddiy kirish sahifasi o'rniga)."""
    params = {"login": "1"}
    if next_url:
        params["next"] = next_url
    return reverse("tgapp:entry") + "?" + urlencode(params)


def normalize_language(code: str | None) -> str | None:
    """Telegram `language_code` ("ru", "en-US", "uz") → sayt tili (uz/ru/en). Mos kelmasa None."""
    if not code:
        return None
    code = code.lower().replace("_", "-")
    codes = [c for c, _name in settings.LANGUAGES]
    if code in codes:
        return code
    base = code.split("-")[0]
    return base if base in codes else None


def preferred_language(telegram_id: int, telegram_language: str, customer=None) -> str:
    """Boshlang'ich til: mijoz yozuvidagi til → botda tanlangan til → Telegram tili → standart."""
    codes = [c for c, _name in settings.LANGUAGES]
    if customer is not None and customer.language in codes:
        return customer.language
    cached = cache.get(BOT_LANG_CACHE_KEY.format(telegram_id))
    if cached in codes:
        return cached
    return normalize_language(telegram_language) or settings.LANGUAGE_CODE


def is_https_url(url: str) -> bool:
    """Telegram web_app tugmasi faqat HTTPS manzilni qabul qiladi (localhost va IP emas)."""
    match = re.match(r"^https://([^/:?#]+)", url or "")
    if not match:
        return False
    host = match.group(1).lower()
    return "." in host and host != "localhost" and not host.startswith("127.") and not host[-1].isdigit()
