"""Telegram Mini App: kirish nuqtasi (/tg/), initData tekshiruvi, kontakt orqali kirish holati.

Oqim:
1. Bot menyusi yoki web_app tugmasi `/tg/` ni ochadi; `tgapp.js` `Telegram.WebApp.initData` ni `/tg/auth/` ga yuboradi.
2. Server initData imzosini tekshiradi. Shu Telegram ID tasdiqlangan kontakt orqali bog'langan mijoz bo'lsa —
   darhol kiritiladi (sessiya kaliti yangilanadi). Aks holda tasdiqlangan Telegram ID sessiyada "kutilmoqda"
   (`tg_pending`) sifatida saqlanadi; mijoz xohlasa saytni kirmasdan ko'raveradi.
3. Kirish kerak bo'lsa (kabinet va h.k.) — "Raqamni ulashish" qadami: rozilik → `Telegram.WebApp.requestContact()`.
   Telegram kontaktni botga oddiy tasdiqlangan kontakt xabari sifatida yuboradi, bot uni `bind_verified_contact`
   orqali mijozga bog'laydi. Mini App `/tg/status/` ni so'rab turadi va bog'langach mijozni kiritadi.

Telegram ID mijozga faqat tasdiqlangan kontakt orqali bog'lanadi (bot) — bu yerda hech narsa bog'lanmaydi.
"""

import logging
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse, translate_url
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import get_language, get_language_from_path, override
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from apps.customers.middleware import login_customer, logout_customer
from apps.customers.models import Customer
from apps.customers.security import client_ip, current_customer, rate_limited

from .initdata import InitDataError, validate_init_data
from .utils import (
    SESSION_CONSENT,
    SESSION_LANG_DONE,
    SESSION_NEXT,
    SESSION_PENDING,
    SESSION_WEBAPP,
    is_mini_app_path,
    is_staff_path,
    preferred_language,
)

logger = logging.getLogger(__name__)

AUTH_RATE_LIMIT = (300, 3600)  # bitta IP dan soatiga (mobil operatorlarda ko'p mijoz bitta IP ortida)


def _safe_next(request) -> str:
    """Faqat shu saytdagi nisbiy yo'l; Mini App kirish sahifasi va xodimlar sahifalari emas."""
    candidate = (request.POST.get("next") or request.GET.get("next") or "").strip()
    if (
        not candidate.startswith("/")
        or candidate.startswith("//")
        or not url_has_allowed_host_and_scheme(candidate, allowed_hosts={request.get_host()})
    ):
        return ""
    path = candidate.split("?", 1)[0]
    if is_mini_app_path(path) or is_staff_path(path):
        return ""
    return candidate


def _in_language(url: str, lang: str) -> str:
    """Sayt ichidagi yo'lni boshqa tilga o'tkazadi (/kabinet/ → /ru/kabinet/). O'tkazib bo'lmasa — o'zi."""
    source = get_language_from_path(url.split("?", 1)[0]) or settings.LANGUAGE_CODE
    with override(source):
        return translate_url(url, lang)


def _home(lang: str) -> str:
    with override(lang):
        return reverse("pages:home")


def _verified_customer(telegram_id) -> Customer | None:
    return Customer.objects.filter(telegram_id=telegram_id, telegram_verified_at__isnull=False).first()


def _clear_pending(request) -> None:
    for key in (SESSION_PENDING, SESSION_NEXT, SESSION_CONSENT):
        request.session.pop(key, None)


def _json(status: str, redirect: str = "", message: str = "", http_status: int = 200) -> JsonResponse:
    return JsonResponse({"status": status, "redirect": redirect, "message": message}, status=http_status)


@never_cache
@ensure_csrf_cookie
@require_GET
def entry(request):
    """Mini App kirish nuqtasi: yuklanish, kerak bo'lsa "Raqamni ulashish" qadami."""
    next_url = _safe_next(request)
    return render(
        request,
        "telegram_app/entry.html",
        {
            "tg_force_script": True,
            "next_url": next_url,
            "want_login": request.GET.get("login") == "1",
            "continue_url": next_url if next_url and request.GET.get("login") != "1" else reverse("pages:home"),
            "bot_url": f"https://t.me/{settings.TELEGRAM_BOT_USERNAME}" if settings.TELEGRAM_BOT_USERNAME else "",
        },
    )


@never_cache
@require_POST
def auth(request):
    """`initData` ni tekshiradi: tasdiqlangan mijoz — kiritiladi; aks holda kontakt kutiladi."""
    if rate_limited(f"tgauth:ip:{client_ip(request)}", *AUTH_RATE_LIMIT):
        return _json("error", message=_("Too many attempts. Please try again later."), http_status=429)
    try:
        data = validate_init_data(
            request.POST.get("init_data", ""), settings.TELEGRAM_BOT_TOKEN, settings.TELEGRAM_INITDATA_MAX_AGE
        )
    except InitDataError as exc:
        logger.info("Mini App initData rad etildi: %s", exc.reason)
        return _json(
            "error",
            message=_("Could not confirm the data from Telegram. Close the app and open it again from our bot."),
            http_status=403,
        )

    want_login = request.POST.get("login") == "1"
    next_url = _safe_next(request)
    customer = _verified_customer(data.user_id)
    current = current_customer(request)
    if current is not None and (customer is None or current.pk != customer.pk):
        # Sessiyadagi mijoz boshqa (yoki bog'lanmagan) — Mini App'ni ochgan Telegram akkauntiga tegishli emas
        logout_customer(request)
        current = None
    request.session[SESSION_WEBAPP] = True

    # Boshlang'ich til bir marta (mijoz/bot/Telegram tilidan); keyin foydalanuvchi tanlagan til hurmat qilinadi
    lang = get_language()
    if not request.session.get(SESSION_LANG_DONE):
        lang = preferred_language(data.user_id, data.language_code, customer)
        request.session[SESSION_LANG_DONE] = True

    if customer is not None:
        if current is None:
            login_customer(request, customer)
        _clear_pending(request)
        target = _in_language(next_url, lang) if next_url else _home(lang)
        return _json("ok", redirect=target)

    request.session[SESSION_PENDING] = data.user_id
    if not want_login:
        # Kirish shart emas: sayt kirmasdan ham ishlaydi (katalog, so'rov yuborish)
        return _json("pending", redirect=_in_language(next_url, lang) if next_url else _home(lang))
    if lang != get_language():
        # Kirish qadami foydalanuvchi tilida ko'rsatilsin
        params = {"login": "1"}
        if next_url:
            params["next"] = next_url
        with override(lang):
            entry_url = reverse("tgapp:entry")
        return _json("pending", redirect=f"{entry_url}?{urlencode(params)}")
    request.session[SESSION_NEXT] = _in_language(next_url, lang) if next_url else reverse("customers:cabinet")
    return _json("pending")


@never_cache
@require_POST
def consent(request):
    """"Raqamni ulashish" dan oldin maxfiylik siyosatiga rozilik (sessiyada; kirganda mijoz yozuviga yoziladi)."""
    if not request.session.get(SESSION_PENDING):
        return _json("expired", http_status=409)
    if request.POST.get("consent") not in ("1", "on", "true"):
        return _json(
            "error", message=_("Please confirm that you agree to the privacy policy."), http_status=400
        )
    request.session[SESSION_CONSENT] = timezone.now().isoformat()
    return _json("ok")


@never_cache
@require_GET
def status(request):
    """Mini App har 1,5–2 soniyada so'raydi: bot kontaktni qabul qilib, mijozni bog'ladimi."""
    pending = request.session.get(SESSION_PENDING)
    current = current_customer(request)
    if not pending:
        if current is not None:
            return _json("ok", redirect=reverse("customers:cabinet"))
        return _json("expired")
    customer = _verified_customer(pending)
    if customer is None:
        return _json("pending")
    if request.session.get(SESSION_CONSENT) and not customer.consent_at:
        customer.consent_at = timezone.now()
        customer.save(update_fields=["consent_at"])
    target = request.session.get(SESSION_NEXT) or reverse("customers:cabinet")
    if current is None or current.pk != customer.pk:
        login_customer(request, customer)
    _clear_pending(request)
    messages.success(request, _("You are logged in."))
    return _json("ok", redirect=target)
