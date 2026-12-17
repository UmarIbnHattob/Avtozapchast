import logging
import re

from django.conf import settings

logger = logging.getLogger(__name__)

# SHA-256 barmoq izi: 32 bayt, katta harf, ikki nuqta bilan (AA:BB:...:FF) — Google tekshiruvchisi faqat shu shaklni oladi
FINGERPRINT_RE = re.compile(r"^(?:[0-9A-F]{2}:){31}[0-9A-F]{2}$")


def is_native_app(request) -> bool:
    """Native ilova (Capacitor WebView) `appendUserAgent` orqali UA oxiriga `AutozapchastApp/<versiya>` qo'shadi."""
    ua = request.META.get("HTTP_USER_AGENT", "")
    return settings.MOBILE_APP_UA_TOKEN in ua


def is_ios_device(request) -> bool:
    """iPhone / iPad (iPadOS 13+ Safari o'zini "Macintosh" deb ko'rsatadi — bu holat serverda aniqlanmaydi)."""
    ua = request.META.get("HTTP_USER_AGENT", "")
    return any(token in ua for token in ("iPhone", "iPad", "iPod"))


def normalize_fingerprints(values) -> list[str]:
    """`.env` dagi SHA-256 barmoq izlarini assetlinks.json uchun bir xil shaklga keltiradi.

    Bo'sh joylar olib tashlanadi, katta harfga o'tkaziladi, ikki nuqtasiz 64 belgili hex — "AA:BB:..." ga aylantiriladi.
    Bo'sh qiymatlar va takrorlar tashlanadi; noto'g'ri qiymat logga yoziladi va chiqarilmaydi
    (bitta xato qiymat butun faylni buzmasin).
    """
    if isinstance(values, str):
        values = values.split(",")
    result = []
    for raw in values or []:
        value = re.sub(r"\s+", "", str(raw)).upper()
        if not value:
            continue
        if re.fullmatch(r"[0-9A-F]{64}", value):
            value = ":".join(value[i : i + 2] for i in range(0, 64, 2))
        if not FINGERPRINT_RE.match(value):
            logger.warning("MOBILE_ANDROID_SHA256_FINGERPRINTS: noto'g'ri SHA-256 barmoq izi e'tiborsiz qoldirildi: %r", raw)
            continue
        if value not in result:
            result.append(value)
    return result
