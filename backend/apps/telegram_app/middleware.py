"""Telegram Web (web.telegram.org) Mini App'ni iframe ichida ochadi — sarlavhalar va cookie'lar shunga moslanadi.

1. `FrameAncestorsMiddleware` — mijoz sahifalariga `Content-Security-Policy: frame-ancestors 'self' <Telegram>`
   qo'yiladi va `X-Frame-Options: DENY` olib tashlanadi. Sabab: X-Frame-Options ruxsat etilgan manbalar ro'yxatini
   qo'llamaydi (ALLOW-FROM eskirgan), CSP `frame-ancestors` esa barcha zamonaviy brauzerlarda ishlaydi va
   faqat Telegram domenlariga ruxsat beradi — boshqa saytlar sahifani iframe'ga ololmaydi (clickjacking himoyasi
   saqlanadi). Mini App ichida mijoz butun sayt bo'ylab yuradi (katalog, so'rov, kabinet), shuning uchun bu
   barcha mijoz sahifalariga tegishli. `/manager/` va `/admin/` — doim `DENY` + `frame-ancestors 'none'`.
   Django sozlamasi `X_FRAME_OPTIONS = "DENY"` o'zgarmaydi (standart himoya).

2. `MiniAppCookieMiddleware` — production'da (cookie'lar `Secure`) Mini App kontekstidagi javoblarda sessiya va
   CSRF cookie'lari `SameSite=None; Secure` qilib yuboriladi: aks holda Telegram Web iframe'ida (uchinchi tomon
   konteksti) brauzer ularni saqlamaydi va kirish/forma ishlamaydi. Oddiy saytda cookie'lar `Lax` bo'lib qoladi.
   CSRF himoyasi o'zgarmaydi: har bir POST da CSRF token va Origin/Referer tekshiruvi talab qilinadi.
   Mini App konteksti: `/tg/` sahifalari, sessiyada Mini App belgisi yoki so'rov iframe ichidan
   (`Sec-Fetch-Dest: iframe` — boshqa saytlar baribir CSP sababli sahifani ko'rsata olmaydi).
   Xodimlar uchun hech qachon: `/manager/`, `/admin/` (til prefiksi bilan ham) va xodim (is_staff) sessiyasida
   cookie'lar `Lax` bo'lib qoladi — Mini App belgisi bo'lgan brauzerda xodim kirsa ham.
"""

from django.conf import settings

from .utils import is_mini_app, is_mini_app_path, is_staff_path

TELEGRAM_FRAME_ANCESTORS = ("https://web.telegram.org", "https://*.telegram.org")


def _add_frame_ancestors(response, value: str) -> None:
    csp = response.get("Content-Security-Policy")
    if csp is None:
        response["Content-Security-Policy"] = f"frame-ancestors {value}"
    elif "frame-ancestors" not in csp:
        response["Content-Security-Policy"] = f"{csp.rstrip('; ')}; frame-ancestors {value}"


class FrameAncestorsMiddleware:
    """`XFrameOptionsMiddleware` dan KEYIN ro'yxatga qo'yiladi (javobni undan oldin ko'radi)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if is_staff_path(request.path):
            response["X-Frame-Options"] = "DENY"
            _add_frame_ancestors(response, "'none'")
            return response
        if response.has_header("X-Frame-Options"):
            # Ko'rinish o'zi aniq belgilagan (masalan, @xframe_options_deny) — tegilmaydi
            return response
        response.xframe_options_exempt = True
        _add_frame_ancestors(response, " ".join(("'self'",) + TELEGRAM_FRAME_ANCESTORS))
        return response


def _is_staff_request(request) -> bool:
    """Xodim sahifasi yoki xodim sessiyasi (kirish / chiqish javobida ham `request.user` yangilangan bo'ladi)."""
    if is_staff_path(request.path):
        return True
    user = getattr(request, "user", None)
    try:
        return bool(user is not None and user.is_authenticated and user.is_staff)
    except Exception:  # noqa: BLE001 — foydalanuvchi o'qilmasa xavfsiz tomonga: cookie o'zgartirilmaydi
        return True


def is_mini_app_request(request) -> bool:
    if is_mini_app_path(request.path) or request.headers.get("Sec-Fetch-Dest") == "iframe":
        return True
    try:
        return is_mini_app(request)
    except Exception:  # noqa: BLE001 — sessiya o'qilmasa oddiy cookie qoldiriladi
        return False


class MiniAppCookieMiddleware:
    """`SessionMiddleware` va `CsrfViewMiddleware` dan OLDIN ro'yxatga qo'yiladi (ular qo'ygan cookie'larni ko'radi)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        cookies = (
            (settings.SESSION_COOKIE_NAME, settings.SESSION_COOKIE_SECURE),
            (settings.CSRF_COOKIE_NAME, settings.CSRF_COOKIE_SECURE),
        )
        # SameSite=None faqat Secure cookie bilan qabul qilinadi (lokal http/DEBUG — o'zgartirilmaydi)
        targets = [name for name, secure in cookies if secure and name in response.cookies]
        if targets and not _is_staff_request(request) and is_mini_app_request(request):
            for name in targets:
                response.cookies[name]["samesite"] = "None"
                response.cookies[name]["secure"] = True
        return response
