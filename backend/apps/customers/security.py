"""Sayt uchun umumiy yordamchilar: mijozni olish, IP manzil, so'rovlar sonini cheklash (rate limit)."""

from django.core.cache import cache
from django.utils.http import url_has_allowed_host_and_scheme


def client_ip(request) -> str:
    """Mijoz IP manzili. Server nginx ortida ishlaydi — X-Forwarded-For dagi birinchi manzil olinadi."""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.META.get("REMOTE_ADDR") or "unknown")[:64]


def rate_limited(key: str, limit: int, window_seconds: int, increment: bool = True) -> bool:
    """`key` bo'yicha `window_seconds` ichida `limit` dan ortiq urinish bo'lsa True qaytaradi.
    `increment=False` — faqat tekshiradi, hisoblagichni oshirmaydi."""
    cache_key = f"rl:{key}"
    current = cache.get(cache_key, 0)
    if current >= limit:
        return True
    if increment:
        if current == 0:
            cache.set(cache_key, 1, window_seconds)
        else:
            try:
                cache.incr(cache_key)
            except ValueError:
                cache.set(cache_key, 1, window_seconds)
    return False


def hit(key: str, window_seconds: int):
    """Hisoblagichni bittaga oshiradi (masalan, muvaffaqiyatli yuborilgandan keyin)."""
    rate_limited(key, 10**9, window_seconds)


def current_customer(request):
    """`request.customer` (lazy obyekt) dan haqiqiy Customer obyektini yoki None ni qaytaradi."""
    customer = getattr(request, "customer", None)
    if not customer:
        return None
    return getattr(customer, "_wrapped", customer)


def safe_next_url(request, default: str) -> str:
    candidate = request.POST.get("next") or request.GET.get("next") or ""
    if candidate and url_has_allowed_host_and_scheme(
        candidate, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return candidate
    return default
