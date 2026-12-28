"""Menejer paneli (telefon uchun). Barcha biznes qoidalari servislarda — bu yerda faqat shakl va javob.

Har bir POST amal: CSRF, huquq tekshiruvi, servisdagi ValidationError — xabar sifatida, so'ng redirect.
"""

import datetime as dt
import mimetypes
import re
from decimal import Decimal
from urllib.parse import quote as urlquote

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth import logout as auth_logout
from django.core.cache import cache
from django.core.exceptions import SuspiciousFileOperation, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import (
    BigIntegerField, Case, Count, IntegerField, OuterRef, Prefetch, Q, Subquery, Sum, Value, When,
)
from django.db.models.functions import Coalesce
from django.http import FileResponse, Http404, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import NoReverseMatch, reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.core.models import BusinessSettings, Holiday
from apps.core.utils import clean_part_number, format_amount, format_decimal, is_uzbek_phone, latin_to_cyrillic, round_up_to
from apps.customers.models import Customer
from apps.customers.security import client_ip, hit, rate_limited
from apps.inquiries import services as inquiry_services
from apps.inquiries.models import Channel, Inquiry, InquiryItem, Quote, ReplyTemplate
from apps.inquiries.supplier_text import supplier_texts
from apps.orders import services as order_services
from apps.orders.models import (
    Order, OrderCancellation, OrderItem, OrderStatusLog, Payment, PaymentClaim, ReturnRequest, Shipment,
)
from apps.suppliers.models import Currency, CurrencyRate, Supplier
from apps.suppliers.pricing import default_shipping_price

from . import forms
from .menu import admin_sections, settings_index
from .permissions import is_panel_user, staff_required

PAGE_SIZE = 20

# Kirish urinishlarini cheklash (parol tanlash / brute force): IP + login bo'yicha va faqat IP bo'yicha
LOGIN_FAILS_PER_USER = 5
LOGIN_FAILS_PER_IP = 30
LOGIN_LOCKOUT_SECONDS = 15 * 60

# Buyurtma ro'yxatidagi holat guruhlari (telefonda chiplar soni kam bo'lsin)
ORDER_GROUPS = {
    "active": [s for s in Order.Status if s not in (
        Order.Status.COMPLETED, Order.Status.CANCELLED, Order.Status.RETURNED)],
    "to_confirm": [Order.Status.AWAITING_CONFIRMATION],
    "awaiting": [Order.Status.AWAITING_ADVANCE],
    "progress": [Order.Status.ADVANCE_RECEIVED, Order.Status.ORDERED_ABROAD, Order.Status.IN_TRANSIT,
                 Order.Status.AT_CUSTOMS],
    "arrived": [Order.Status.ARRIVED, Order.Status.SHIPPED_TO_REGION, Order.Status.READY_FOR_PICKUP],
    "completed": [Order.Status.COMPLETED],
    "closed": [Order.Status.CANCELLED, Order.Status.RETURNED],
    "all": None,
}


def _group_label(key):
    # gettext modul yuklanganda emas, so'rov vaqtida tarjima qilinishi uchun
    labels = {
        "active": _("Active"), "to_confirm": _("To confirm"), "awaiting": _("Awaiting advance"),
        "progress": _("In progress"),
        "arrived": _("Arrived / shipped"), "completed": _("Completed"), "closed": _("Cancelled / returned"),
        "all": _("All"),
    }
    return labels[key]


# --- Yordamchilar --------------------------------------------------------------------


def _public_url(obj) -> str:
    """Mijoz sahifasining to'liq manzili (ochiq sayt qismi hali ulanmagan bo'lsa — bo'sh)."""
    try:
        return settings.SITE_URL + obj.get_public_url()
    except NoReverseMatch:
        return ""


def _share_url(url: str, text: str = "") -> str:
    if not url:
        return ""
    share = "https://t.me/share/url?url=" + urlquote(url, safe="")
    if text:
        share += "&text=" + urlquote(text, safe="")
    return share


def _error_messages(request, exc: ValidationError):
    for message in exc.messages:
        messages.error(request, message)


def _form_errors(request, form):
    for field, errors in form.errors.items():
        label = form.fields[field].label if field in form.fields and form.fields[field].label else ""
        for error in errors:
            messages.error(request, f"{label}: {error}" if label else error)


def _paginate(request, queryset):
    paginator = Paginator(queryset, PAGE_SIZE)
    page = paginator.get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return page, params.urlencode()


def _is_htmx(request) -> bool:
    return request.headers.get("HX-Request") == "true"


# --- Kirish / chiqish -----------------------------------------------------------------


def login_view(request):
    next_url = request.POST.get("next") or request.GET.get("next") or ""
    if not url_has_allowed_host_and_scheme(next_url, {request.get_host()}, request.is_secure()):
        next_url = ""
    if is_panel_user(request.user) and request.method == "GET":
        return redirect(next_url or "manager:dashboard")
    form = forms.StaffLoginForm(request, data=request.POST or None)
    if request.method == "POST":
        ip = client_ip(request)
        username = (request.POST.get("username") or "").strip().lower()[:150]
        user_key = f"mgr-login:{ip}:{username}"
        ip_key = f"mgr-login-ip:{ip}"
        locked = rate_limited(user_key, LOGIN_FAILS_PER_USER, LOGIN_LOCKOUT_SECONDS, increment=False) or (
            rate_limited(ip_key, LOGIN_FAILS_PER_IP, LOGIN_LOCKOUT_SECONDS, increment=False)
        )
        if locked:
            # Bloklash muddati tugaguncha parol umuman tekshirilmaydi
            return render(request, "manager/login.html", {
                "form": forms.StaffLoginForm(request, initial={"username": request.POST.get("username", "")}),
                "next": next_url,
                "locked_error": _("Too many failed login attempts. Try again in %(minutes)s minutes.")
                % {"minutes": LOGIN_LOCKOUT_SECONDS // 60},
            }, status=429)
        if form.is_valid():
            cache.delete(f"rl:{user_key}")  # muvaffaqiyatli kirish — shu login hisoblagichi tozalanadi
            auth_login(request, form.get_user())
            return redirect(next_url or "manager:dashboard")
        hit(user_key, LOGIN_LOCKOUT_SECONDS)
        hit(ip_key, LOGIN_LOCKOUT_SECONDS)
    return render(request, "manager/login.html", {"form": form, "next": next_url})


def logout_view(request):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    auth_logout(request)
    return redirect("manager:login")


# --- Bosh sahifa --------------------------------------------------------------------


@staff_required
def dashboard(request):
    S = Inquiry.Status
    inq = Inquiry.objects.aggregate(
        new=Count("pk", filter=Q(status=S.NEW)),
        in_review=Count("pk", filter=Q(status=S.IN_REVIEW)),
        needs_info=Count("pk", filter=Q(status=S.NEEDS_INFO)),
        quoted=Count("pk", filter=Q(status=S.QUOTED)),
    )
    groups = {key: ORDER_GROUPS[key] for key in ("to_confirm", "awaiting", "progress", "arrived")}
    orders = Order.objects.aggregate(
        **{key: Count("pk", filter=Q(status__in=statuses)) for key, statuses in groups.items()}
    )
    returns = ReturnRequest.objects.filter(
        status__in=[ReturnRequest.Status.REQUESTED, ReturnRequest.Status.APPROVED]
    ).count()
    refunds_due = OrderCancellation.objects.filter(refunded_at__isnull=True, refund_amount__gt=0).count()
    # Mijozlar QR orqali to'lab, chek yuborgan — tasdiqlash kutilmoqda
    claims_pending = PaymentClaim.objects.filter(status=PaymentClaim.Status.PENDING).count()
    missing_rates = _missing_rate_currencies()
    latest = (
        Inquiry.objects.filter(status__in=[S.NEW, S.NEEDS_INFO])
        .select_related("customer", "manager", "make", "model", "region")
        .prefetch_related("items")[:5]
    )
    return render(request, "manager/dashboard.html", {
        "inq": inq,
        "orders": orders,
        "returns_pending": returns,
        "refunds_due": refunds_due,
        "claims_pending": claims_pending,
        "missing_rates": missing_rates,
        "latest": latest,
        "channel_chart": _channel_chart(),
        "week_chart": _week_chart(),
        "nav": "home",
    })


CHANNEL_CHART_DAYS = 30


def _ratio(value: int, top: int) -> str:
    """Diagramma ustuni uchun 0..1 ulush — CSS `--v` qiymati (lokalizatsiyasiz, nuqta bilan)."""
    return f"{(value / top) if top else 0:.3f}"


def _channel_chart() -> dict:
    """Bosh sahifa: oxirgi 30 kunda kanallar bo'yicha so'rovlar soni (faqat ko'rinish uchun)."""
    since = timezone.now() - dt.timedelta(days=CHANNEL_CHART_DAYS)
    counts = dict(
        Inquiry.objects.filter(created_at__gte=since).values_list("channel").annotate(n=Count("pk")).values_list(
            "channel", "n"
        )
    )
    top = max(counts.values(), default=0)
    rows = [
        {"value": value, "label": label, "count": counts.get(value, 0), "ratio": _ratio(counts.get(value, 0), top)}
        for value, label in Channel.choices
    ]
    return {"rows": rows, "total": sum(counts.values()), "days": CHANNEL_CHART_DAYS}


def _week_chart() -> dict:
    """Bosh sahifa: oxirgi 7 kun (bugun bilan) har kuni kelgan so'rovlar; dam olish va bayram kunlari belgilanadi."""
    from django.db.models.functions import TruncDate

    from apps.core.utils import is_business_day

    today = timezone.localdate()
    days = [today - dt.timedelta(days=offset) for offset in range(6, -1, -1)]
    counts = dict(
        Inquiry.objects.filter(created_at__date__gte=days[0])
        .annotate(day=TruncDate("created_at", tzinfo=timezone.get_current_timezone()))
        .values("day").annotate(n=Count("pk")).values_list("day", "n")
    )
    holidays = set(Holiday.objects.filter(date__gte=days[0], date__lte=today).values_list("date", flat=True))
    saturday = BusinessSettings.get().saturday_is_workday
    top = max(counts.values(), default=0)
    rows = [
        {
            "date": day, "count": counts.get(day, 0), "ratio": _ratio(counts.get(day, 0), top),
            "off": not is_business_day(day, holidays, saturday), "today": day == today,
        }
        for day in days
    ]
    return {"rows": rows, "total": sum(row["count"] for row in rows)}


def _missing_rate_currencies() -> list[str]:
    """Ishlatiladigan valyutalar (faol yetkazib beruvchilar valyutalari, ular bo'lmasa — USD) ichida bugungi
    kursi kiritilmaganlari. Bitta valyutaning kursi kiritilgani boshqasining eskirganini yashirmasin."""
    used = set(Supplier.objects.filter(is_active=True).values_list("currency", flat=True)) or {Currency.USD}
    used.discard(Currency.UZS)
    entered = set(
        CurrencyRate.objects.filter(date=timezone.localdate(), currency__in=used).values_list("currency", flat=True)
    )
    return sorted(used - entered)


@staff_required
def more(request):
    return render(request, "manager/more.html", {
        "nav": "more", "admin_sections": admin_sections(request.user), "settings_index": settings_index(request.user),
    })


# --- So'rovlar ro'yxati ----------------------------------------------------------------


def _inquiry_search(qs, q):
    q = q.strip()
    if not q:
        return qs
    cond = (
        Q(number__icontains=q) | Q(customer__name__icontains=q) | Q(customer__phone__icontains=q)
        | Q(vin__icontains=q.replace(" ", "")) | Q(items__name__icontains=q) | Q(items__part_number__icontains=q)
        | Q(customer__instagram_username__icontains=q.lstrip("@"))
        | Q(customer__telegram_username__icontains=q.lstrip("@")) | Q(vehicle_text__icontains=q)
    )
    digits = "".join(ch for ch in q if ch.isdigit())
    if len(digits) >= 4:
        cond |= Q(customer__phone__contains=digits[-9:])
    clean = clean_part_number(q)
    if len(clean) >= 4:
        # Qism raqami bazada chiziqcha/bo'shliq bilan yozilgan bo'lishi mumkin: belgilar orasida ajratgichlarga ruxsat
        pattern = "[^0-9A-Za-zА-Яа-яЁё]*".join(re.escape(ch) for ch in clean)
        cond |= Q(items__part_number__iregex=pattern) | Q(items__quotes__part_number__iregex=pattern)
    return qs.filter(cond).distinct()


def _inquiry_filtered(params, user):
    """So'rovlar ro'yxati filtri (ro'yxat sahifasi va planshetdagi tafsilot yonidagi ro'yxat uchun bitta joyda)."""
    status = params.get("status", "open")
    channel = params.get("channel", "")
    q = params.get("q", "")
    qs = Inquiry.objects.select_related("customer", "manager", "make", "model", "region").prefetch_related("items")
    if status == "open":
        qs = qs.filter(status__in=Inquiry.OPEN_STATUSES)
    elif status == "mine":
        qs = qs.filter(manager=user, status__in=Inquiry.OPEN_STATUSES)
    elif status in Inquiry.Status.values:
        qs = qs.filter(status=status)
    else:
        status = "all"
    if channel in Channel.values:
        qs = qs.filter(channel=channel)
    else:
        channel = ""
    qs = _inquiry_search(qs, q)
    # Ochiq so'rovlar birinchi, keyin eng yangilari
    qs = qs.annotate(
        open_first=Case(When(status__in=Inquiry.OPEN_STATUSES, then=Value(0)), default=Value(1),
                        output_field=IntegerField())
    ).order_by("open_first", "-created_at")
    return qs, status, channel, q


# Planshetda (≥1024px) so'rov sahifasi yonida ko'rsatiladigan ro'yxat uzunligi
SIDEBAR_SIZE = 30
LIST_QS_SESSION_KEY = "manager_inquiry_list_qs"


@staff_required
def inquiry_list(request):
    qs, status, channel, q = _inquiry_filtered(request.GET, request.user)
    page, querystring = _paginate(request, qs)
    # Planshetdagi "ro'yxat + tafsilot" ko'rinishi uchun: oxirgi filtr (faqat ko'rinish holati)
    request.session[LIST_QS_SESSION_KEY] = querystring
    status_chips = [("open", _("Open")), ("mine", _("Mine"))] + [
        (s.value, s.label) for s in Inquiry.Status
    ] + [("all", _("All"))]
    return render(request, "manager/inquiry_list.html", {
        "page": page,
        "querystring": querystring,
        "status": status,
        "channel": channel,
        "q": q,
        "status_chips": status_chips,
        "channel_chips": Channel.choices,
        "nav": "inquiries",
    })


def _inquiry_sidebar(request):
    """Planshetda so'rov sahifasining chap ustuni: oxirgi ochilgan ro'yxat filtri bo'yicha birinchi so'rovlar."""
    from django.http import QueryDict

    querystring = request.session.get(LIST_QS_SESSION_KEY, "")
    qs, _status, _channel, _q = _inquiry_filtered(QueryDict(querystring), request.user)
    return {"items": list(qs[:SIDEBAR_SIZE]), "querystring": querystring}


@staff_required
def inquiry_add(request):
    form = forms.QuickAddForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            customer = _quick_add_customer(data)
            inquiry = inquiry_services.create_inquiry(
                customer,
                data["parts"],
                channel=data["channel"],
                notify=True,
                vin=data["vin"],
                vehicle_text=data["vehicle_text"],
                region=data["region"],
                customer_comment=data["comment"],
                manager=request.user,
                language=customer.language or settings.LANGUAGE_CODE,
            )
        except ValidationError as exc:
            _error_messages(request, exc)
        else:
            messages.success(request, _("Request %(number)s created.") % {"number": inquiry.number})
            return redirect("manager:inquiry", pk=inquiry.pk)
    return render(request, "manager/inquiry_add.html", {"form": form, "nav": "add"})


def _quick_add_customer(data) -> Customer:
    phone, username, channel = data["phone"], data["username"], data["channel"]
    telegram_username = username if channel == Channel.TELEGRAM else ""
    instagram_username = username if channel != Channel.TELEGRAM else ""
    if not phone and telegram_username:
        # Telegram foydalanuvchi nomi bo'yicha mavjud mijozni qidiramiz (servis buni qilmaydi)
        existing = Customer.objects.filter(telegram_username__iexact=telegram_username).first()
        if existing:
            changed = []
            for field in ("name", "region"):
                if data[field] and not getattr(existing, field):
                    setattr(existing, field, data[field])
                    changed.append(field)
            if changed:
                existing.save(update_fields=changed)
            return existing
    return inquiry_services.get_or_create_customer(
        phone=phone,
        name=data["name"],
        region=data["region"],
        telegram_username=telegram_username,
        instagram_username=instagram_username,
        trusted=True,  # menejer kiritgan ma'lumot — mavjud mijozning bo'sh maydonlari to'ldiriladi
    )


# --- So'rov sahifasi ---------------------------------------------------------------------


def _inquiry_queryset():
    quotes = Quote.objects.select_related("supplier", "created_by").order_by("sale_price", "id")
    return Inquiry.objects.select_related(
        "customer", "customer__region", "manager", "make", "model", "modification", "region", "vehicle_type"
    ).prefetch_related(Prefetch("items", queryset=InquiryItem.objects.prefetch_related(
        Prefetch("quotes", queryset=quotes))))


def _supplier_options():
    """Yetkazib beruvchi tanlanganda valyuta va ustama avtomatik qo'yilishi uchun (data-атрибутлар)."""
    result = []
    for supplier in Supplier.objects.filter(is_active=True):
        markup, _min = inquiry_services.default_markup(supplier.country)
        result.append({"pk": supplier.pk, "currency": supplier.currency, "markup": markup})
    return result


def _quote_initial(stock_part=None):
    """Bo'sh variant shakli. `stock_part` — so'ralgan qism omborda bo'lsa: ombor usuli, muddati va qism tayyor."""
    initial = inquiry_services.quote_defaults(in_stock=stock_part is not None)
    markup, _min = inquiry_services.default_markup("")
    initial.update({
        "markup_percent": markup, "currency": Currency.USD, "cost": None,
        "shipping_method": Quote.ShippingMethod.AIR,
    })
    if stock_part is not None:
        initial.update({
            "shipping_method": Quote.ShippingMethod.STOCK, "brand_name": stock_part.brand.name,
            "part_number": stock_part.number,
            "kind": Quote.Kind.ORIGINAL if stock_part.brand.is_original else Quote.Kind.ANALOG,
        })
    return initial


# Nusxa olishda ko'chiriladigan (qismga oid) maydonlar — olib kelish maydonlari va muddat yangidan kiritiladi
QUOTE_COPY_FIELDS = (
    "kind", "brand_name", "part_number", "supplier", "cost", "currency", "markup_percent", "weight_kg", "note",
)


def _quote_history_initial(source: Quote) -> dict:
    """Narx tarixidan: qism, yetkazib beruvchi, tannarx va olib kelish usuli ko'chiriladi. Sotuv narxi bugungi
    kurs bo'yicha qayta hisoblanadi; olib kelish narxi va mijozga izoh ko'chirilmaydi. Hech narsa saqlanmaydi."""
    # Ombordan berilgan narx: qism hozir omborda bo'lmasligi mumkin — odatdagi (chet eldan) usul qoladi
    initial = _quote_initial()
    for name in QUOTE_COPY_FIELDS:
        if name != "note":
            value = getattr(source, name)
            initial[name] = value.pk if name == "supplier" and value else value
    if source.shipping_method and source.shipping_method != Quote.ShippingMethod.STOCK:
        initial["shipping_method"] = source.shipping_method
    return initial


def _quote_copy_initial(source: Quote, method: str) -> dict:
    """Variantni boshqa olib kelish usuli bilan nusxalash: qism ma'lumotlari ko'chiriladi, olib kelish narxi,
    xarajati va muddat bo'sh (standart) — menejer yangi usul bo'yicha kiritadi. Hech narsa saqlanmaydi."""
    initial = _quote_initial()
    for name in QUOTE_COPY_FIELDS:
        value = getattr(source, name)
        initial[name] = value.pk if name == "supplier" and value else value
    # Qism narxi qo'lda o'zgartirilgan bo'lsa — nusxada ham saqlanadi
    result, _error = inquiry_services.price_preview(
        source.cost, source.currency, source.markup_percent, rate=source.rate,
        customer=source.item.inquiry.customer,
    )
    if not result or result["calc"].sale_price != source.sale_price:
        initial["sale_price"] = source.sale_price
    initial["shipping_method"] = method
    if method == Quote.ShippingMethod.STOCK:
        initial.update(inquiry_services.quote_defaults(in_stock=True))
    return initial


def _shipping_alternatives(quote: Quote):
    """Nusxalash tugmalari uchun: variantning hozirgi usulidan boshqa olib kelish usullari."""
    return [(value, label) for value, label in Quote.ShippingMethod.choices if value != quote.shipping_method]


@staff_required
def inquiry_detail(request, pk):
    return _render_inquiry(request, pk)


def _render_inquiry(request, pk, bound_form=None, bound_item_pk=None, status=200):
    """So'rov sahifasi. `bound_form` — xato bilan qaytgan variant shakli (kiritilgan ma'lumot saqlanadi)."""
    inquiry = get_object_or_404(_inquiry_queryset(), pk=pk)
    items = list(inquiry.items.all())
    public_url = _public_url(inquiry)
    share_text = _("Prices for request %(number)s") % {"number": inquiry.number}
    open_item = str(bound_item_pk) if bound_item_pk else request.GET.get("item")
    # "Boshqa usul bilan nusxa": ?item=<qism>&copy=<variant>&method=<usul> — shakl oldindan to'ldiriladi
    copy_pk, copy_method = request.GET.get("copy", ""), request.GET.get("method", "")
    if copy_method not in Quote.ShippingMethod.values:
        copy_pk = ""
    stock_parts = inquiry_services.stock_parts([item.part_number for item in items])
    history_pk = request.GET.get("history", "")
    for item in items:
        item.copy_source = item.history_source = None
        item.price_history = [] if inquiry.status == Inquiry.Status.ACCEPTED else inquiry_services.price_history(item)
        item.stock_part = stock_parts.get(clean_part_number(item.part_number))
        if bound_form is not None and item.pk == bound_item_pk:
            item.quote_form = bound_form
        else:
            initial = _quote_initial(item.stock_part)
            if copy_pk and str(item.pk) == open_item:
                source = next((q for q in item.quotes.all() if str(q.pk) == copy_pk), None)
                if source is not None:
                    item.copy_source = source
                    initial = _quote_copy_initial(source, copy_method)
            elif history_pk.isdigit() and str(item.pk) == open_item:
                # Narx tarixidagi "Shu narxni olish": tarix shaklga yozilgan raqam bo'yicha ham chiqadi
                item.history_source = Quote.objects.select_related("supplier").filter(pk=history_pk).first()
                if item.history_source is not None:
                    initial = _quote_history_initial(item.history_source)
            item.quote_form = forms.QuoteForm(initial=initial, prefix=f"q{item.pk}")
        # Shakl oldindan to'ldirilgan bo'lsa, narx hisobi darhol ko'rinadi
        item.load_preview = bool(item.quote_form.is_bound or item.copy_source or item.history_source)
        item.form_open = str(item.pk) == open_item or not item.quotes.all()
        for quote in item.quotes.all():
            quote.shipping_alternatives = _shipping_alternatives(quote)
    quotes_count = sum(len(item.quotes.all()) for item in items)
    return render(request, "manager/inquiry_detail.html", {
        "inquiry": inquiry,
        "items": items,
        "customer": inquiry.customer,
        "public_url": public_url,
        "share_url": _share_url(public_url, share_text),
        "quotes_count": quotes_count,
        "editable": inquiry.status != Inquiry.Status.ACCEPTED,
        "orders": inquiry.orders.all(),
        "supplier_options": _supplier_options(),
        "reject_reasons": Inquiry.RejectReason.choices,
        "supplier_texts": supplier_texts(inquiry, items) if items else [],
        "reply_templates": _reply_templates(inquiry),
        "customer_language": dict(settings.LANGUAGES).get(inquiry.customer.language or inquiry.language, ""),
        "brand_suggestions": _brand_suggestions(),
        "note_form": forms.NoteForm(initial={"manager_note": inquiry.manager_note}),
        "reachable": _customer_reachable(inquiry.customer, getattr(inquiry, "notify_chat_id", None)),
        "has_valid_quotes": any(
            not quote.is_expired for item in items for quote in item.quotes.all()
        ),
        "sidebar": _inquiry_sidebar(request),
        "nav": "inquiries",
    }, status=status)


def _reply_templates(inquiry) -> list[dict]:
    """Tayyor savollar: tugma — xodim tilida, matn — mijoz tilida (panel matnni yozuv maydoniga qo'yadi)."""
    language = inquiry.customer.language or inquiry.language
    return [
        {"title": template.title, "text": template.text_for(language)}
        for template in ReplyTemplate.objects.filter(is_active=True)
    ]


def _customer_reachable(customer, extra_chat_id=None) -> bool:
    """Mijozga avtomatik xabar boradimi: Telegram (mijoz akkaunti yoki yozuvga obuna chat) yoki
    (sozlamada yoqilgan bo'lsa) O'zbekiston raqamiga SMS."""
    if customer.telegram_id or extra_chat_id:
        return True
    return bool(
        customer.phone and is_uzbek_phone(customer.phone) and BusinessSettings.get().sms_notifications_enabled
    )


def _warn_unreachable(request, inquiry):
    messages.warning(
        request,
        _("The customer has no Telegram/SMS — send the link manually: %(url)s")
        % {"url": _public_url(inquiry) or inquiry.number},
    )


def _brand_suggestions():
    from apps.catalog.models import Brand

    return list(Brand.objects.order_by("name").values_list("name", flat=True)[:300])


@staff_required
@require_POST
def inquiry_status(request, pk):
    inquiry = get_object_or_404(Inquiry, pk=pk)
    form = forms.InquiryStatusForm(request.POST)
    if not form.is_valid():
        _form_errors(request, form)
        return redirect("manager:inquiry", pk=pk)
    data = form.cleaned_data
    try:
        inquiry = inquiry_services.change_inquiry_status(
            inquiry, data["status"], user=request.user, message=data["message"].strip(), reason=data["reason"]
        )
    except ValidationError as exc:
        _error_messages(request, exc)
    else:
        messages.success(request, _("Status: %(status)s") % {"status": inquiry.get_status_display()})
        # Aniqlik so'rash / topilmadi — mijozga xabar ketadi; kanal yo'q bo'lsa menejer o'zi yuborishi kerak
        if data["status"] in (Inquiry.Status.NEEDS_INFO, Inquiry.Status.NOT_FOUND) and not _customer_reachable(
            inquiry.customer, getattr(inquiry, "notify_chat_id", None)
        ):
            _warn_unreachable(request, inquiry)
    return redirect("manager:inquiry", pk=pk)


@staff_required
@require_POST
def inquiry_assign(request, pk):
    inquiry = get_object_or_404(Inquiry, pk=pk)
    inquiry.manager = request.user
    inquiry.save(update_fields=["manager", "updated_at"])
    messages.success(request, _("The request is assigned to you."))
    return redirect("manager:inquiry", pk=pk)


@staff_required
@require_POST
def inquiry_note(request, pk):
    inquiry = get_object_or_404(Inquiry, pk=pk)
    form = forms.NoteForm(request.POST)
    if form.is_valid():
        inquiry.manager_note = form.cleaned_data["manager_note"]
        inquiry.save(update_fields=["manager_note", "updated_at"])
        messages.success(request, _("Note saved."))
    return redirect("manager:inquiry", pk=pk)


@staff_required
@require_POST
def inquiry_send(request, pk):
    inquiry = get_object_or_404(Inquiry.objects.select_related("customer"), pk=pk)
    try:
        inquiry = inquiry_services.send_quotes(inquiry, user=request.user)
    except ValidationError as exc:
        _error_messages(request, exc)
    else:
        if _customer_reachable(inquiry.customer, getattr(inquiry, "notify_chat_id", None)):
            messages.success(request, _("Prices sent to the customer."))
        else:
            # Holat "narx yuborildi", lekin avtomatik xabar ketmaydi — havolani menejer o'zi yuboradi
            messages.success(request, _("Status: %(status)s") % {"status": inquiry.get_status_display()})
            _warn_unreachable(request, inquiry)
    return redirect(reverse("manager:inquiry", kwargs={"pk": pk}) + "#send")


def _rescale_quote_shipping(quotes, old_qty: int, new_qty: int) -> int:
    """Variantlardagi olib kelish narxi va xarajati butun qator uchun yozilgan: son o'zgarganda ular
    proporsional qayta hisoblanadi (mijoz narxi `price_rounding` ga yuqoriga yaxlitlanadi). Qaytaradi:
    o'zgargan variantlar soni."""
    rounding = BusinessSettings.get().price_rounding
    changed = 0
    for quote in quotes:
        fields = []
        if quote.shipping_price:
            quote.shipping_price = round_up_to(Decimal(quote.shipping_price) * new_qty / old_qty, rounding)
            fields.append("shipping_price")
        if quote.shipping_cost:
            quote.shipping_cost = round_up_to(Decimal(quote.shipping_cost) * new_qty / old_qty, 1)
            fields.append("shipping_cost")
        if fields:
            quote.save(update_fields=fields)
            changed += 1
    return changed


@staff_required
@require_POST
def item_quantity(request, pk):
    """Qism sonini tuzatish (tez qo'shishda noto'g'ri o'qilgan bo'lsa). So'rov buyurtmaga aylanmagan bo'lishi kerak.

    - Variantlardagi olib kelish narxi / xarajati (butun qator uchun) yangi songa proporsional moslanadi va
      menejer ogohlantiriladi (variantlarni tekshirib chiqsin).
    - Narxlar mijozga allaqachon yuborilgan bo'lsa ("narx yuborildi"), son faqat "yangilangan narxlarni mijozga
      qayta yuborish" belgisi bilan o'zgaradi: o'zgarish va qayta yuborish bitta tranzaksiyada (yuborib
      bo'lmasa — masalan, barcha variantlar muddati o'tgan — son ham o'zgarmaydi)."""
    item = get_object_or_404(InquiryItem.objects.select_related("inquiry"), pk=pk)
    url = reverse("manager:inquiry", kwargs={"pk": item.inquiry_id}) + f"#item-{item.pk}"
    form = forms.ItemQuantityForm(request.POST)
    if not form.is_valid():
        _form_errors(request, form)
        return redirect(url)
    new_qty = form.cleaned_data["quantity"]
    rescaled, resent = 0, False
    try:
        with transaction.atomic():
            # So'rov qatori qulflanadi: mijoz shu paytda variantni qabul qilsa (`create_order_from_quotes` ham
            # shu qatorni qulflaydi) son buyurtma yaratilgandan keyin o'zgarib qolmasin
            inquiry = Inquiry.objects.select_for_update().get(pk=item.inquiry_id)
            if inquiry.status == Inquiry.Status.ACCEPTED:
                raise ValidationError(_("The request has already become an order."))
            item = InquiryItem.objects.select_for_update().get(pk=item.pk)
            old_qty = item.quantity
            if new_qty != old_qty:
                quotes = list(Quote.objects.select_for_update().filter(item=item))
                if quotes and inquiry.status == Inquiry.Status.QUOTED:
                    if not form.cleaned_data["confirm_resend"]:
                        raise ValidationError(
                            _("Prices have already been sent to the customer. To change the quantity, tick "
                              "“Send the updated prices to the customer again”."),
                            code="resend_required",
                        )
                    resent = True
                item.quantity = new_qty
                item.save(update_fields=["quantity"])
                rescaled = _rescale_quote_shipping(quotes, old_qty, new_qty)
                if resent:
                    inquiry_services.send_quotes(inquiry, user=request.user)
    except ValidationError as exc:
        _error_messages(request, exc)
        return redirect(url)
    messages.success(request, _("Quantity saved."))
    if rescaled:
        messages.warning(request, _("The shipping prices of the options were recalculated for the new quantity. "
                                    "Check the options."))
    if resent:
        messages.success(request, _("Updated prices sent to the customer."))
    return redirect(url)


# --- Variantlar (narx takliflari) ---------------------------------------------------------


def _calc_quote(data, item):
    """Shakl ma'lumotlaridan narx hisobini qaytaradi: (natija, xato). Saqlash va preview bir xil hisoblaydi."""
    # Ombordagi qismda chet eldan olib kelish yo'q: xarajat ham, narx ham 0 (yozib qo'yilgan bo'lsa ham)
    in_stock = data.get("shipping_method") == Quote.ShippingMethod.STOCK
    return inquiry_services.price_preview(
        data["cost"], data["currency"],
        markup_percent=data.get("markup_percent"), supplier=data.get("supplier"), customer=item.inquiry.customer,
        shipping_cost=0 if in_stock else data.get("shipping_cost"),
        shipping_price=0 if in_stock else data.get("shipping_price"),
        weight_kg=None if in_stock else data.get("weight_kg"), quantity=item.quantity,
    )


def _save_quote(request, form, item, quote=None):
    """Shakl to'g'ri bo'lsa variantni saqlaydi. Kurs yo'q bo'lsa — xato qaytaradi."""
    result, error = _calc_quote(form.cleaned_data, item)
    if error:
        return None, error
    obj = form.save(commit=False)
    obj.item = item
    obj.rate = result["rate"]
    obj.markup_percent = result["markup_percent"]
    obj.sale_price = form.cleaned_data.get("sale_price") or result["calc"].sale_price
    obj.shipping_cost = result["shipping"].cost
    obj.shipping_price = result["shipping"].price
    if quote is None:
        obj.created_by = request.user
    obj.save()
    return obj, None


@staff_required
@require_POST
def quote_add(request, item_pk):
    item = get_object_or_404(InquiryItem.objects.select_related("inquiry", "inquiry__customer"), pk=item_pk)
    inquiry = item.inquiry
    url = reverse("manager:inquiry", kwargs={"pk": inquiry.pk})
    if inquiry.status == Inquiry.Status.ACCEPTED:
        messages.error(request, _("The request has already become an order."))
        return redirect(url)
    form = forms.QuoteForm(request.POST, prefix=f"q{item.pk}")
    if not form.is_valid():
        # Shakl kiritilgan ma'lumot bilan qayta chiziladi (telefonda 10+ maydonni qayta terish shart emas)
        messages.error(request, _("Check the highlighted fields."))
        return _render_inquiry(request, inquiry.pk, bound_form=form, bound_item_pk=item.pk)
    quote, error = _save_quote(request, form, item)
    if error:
        form.add_error(None, error)
        messages.error(request, error)
        return _render_inquiry(request, inquiry.pk, bound_form=form, bound_item_pk=item.pk)
    # Yangi so'rovga birinchi variant qo'shilsa — "ko'rib chiqilmoqda" va menejerga biriktiriladi
    if inquiry.status == Inquiry.Status.NEW:
        try:
            inquiry_services.change_inquiry_status(inquiry, Inquiry.Status.IN_REVIEW, user=request.user)
        except ValidationError:
            pass  # shu orada so'rov buyurtmaga aylangan bo'lsa — holat o'zgarmaydi
    elif not inquiry.manager_id:
        inquiry.manager = request.user
        inquiry.save(update_fields=["manager", "updated_at"])
    messages.success(request, _("Option added: part %(price)s so'm, shipping %(shipping)s so'm.") % {
        "price": format_amount(quote.sale_price), "shipping": format_amount(quote.shipping_price)})
    return redirect(f"{url}#item-{item.pk}")


def _quote_editable(request, quote) -> bool:
    if quote.item.inquiry.status == Inquiry.Status.ACCEPTED:
        messages.error(request, _("The request has already become an order — options cannot be changed."))
        return False
    if quote.order_items.exists():
        messages.error(request, _("This option is used in an order."))
        return False
    return True


@staff_required
def quote_edit(request, pk):
    quote = get_object_or_404(
        Quote.objects.select_related("item", "item__inquiry", "item__inquiry__customer", "supplier"), pk=pk
    )
    item, inquiry = quote.item, quote.item.inquiry
    if not _quote_editable(request, quote):
        return redirect("manager:inquiry", pk=inquiry.pk)
    initial = {}
    if request.method != "POST":
        # Narx qo'lda o'zgartirilmagan bo'lsa — maydon bo'sh: tannarx o'zgarsa narx qayta hisoblanadi.
        # Olib kelish xarajati og'irlik bo'yicha taklifga, narxi esa xarajatga teng bo'lsa — ular ham bo'sh.
        result, _error = inquiry_services.price_preview(
            quote.cost, quote.currency, quote.markup_percent, rate=quote.rate, customer=inquiry.customer,
            supplier=quote.supplier, weight_kg=quote.weight_kg, quantity=item.quantity,
            shipping_cost=None, shipping_price=None,
        )
        if result and result["calc"].sale_price == quote.sale_price:
            initial["sale_price"] = None
        if result:
            shipping = result["shipping"]
            cost_is_auto = shipping.suggested_cost is not None and shipping.suggested_cost == quote.shipping_cost
            if cost_is_auto:
                initial["shipping_cost"] = None
            if quote.shipping_price == default_shipping_price(quote.shipping_cost):
                initial["shipping_price"] = None
    form = forms.QuoteForm(request.POST or None, instance=quote, prefix="q", initial=initial)
    if request.method == "POST" and form.is_valid():
        saved, error = _save_quote(request, form, item, quote=quote)
        if error:
            messages.error(request, error)
        else:
            messages.success(request, _("Option saved."))
            return redirect(reverse("manager:inquiry", kwargs={"pk": inquiry.pk}) + f"#item-{item.pk}")
    return render(request, "manager/quote_edit.html", {
        "form": form,
        "quote": quote,
        "item": item,
        "inquiry": inquiry,
        "supplier_options": _supplier_options(),
        "brand_suggestions": _brand_suggestions(),
        "nav": "inquiries",
    })


@staff_required
@require_POST
def quote_delete(request, pk):
    quote = get_object_or_404(Quote.objects.select_related("item", "item__inquiry"), pk=pk)
    inquiry = quote.item.inquiry
    if _quote_editable(request, quote):
        quote.delete()
        messages.success(request, _("Option deleted."))
    return redirect(reverse("manager:inquiry", kwargs={"pk": inquiry.pk}) + f"#item-{quote.item_id}")


@staff_required
@require_POST
def price_preview(request, item_pk):
    """HTMX: variant shaklidagi har bir o'zgarishda narx hisobini qaytaradi."""
    item = get_object_or_404(
        InquiryItem.objects.select_related("inquiry", "inquiry__customer"), pk=item_pk
    )
    prefix = request.POST.get("_prefix") or f"q{item.pk}"
    form = forms.QuoteForm(request.POST, prefix=prefix)
    context = {"item": item}
    # Raqam so'rovda bo'lmasa ham, menejer uni shaklga yozishi bilan shu raqam bo'yicha eski narxlar chiqadi
    typed = clean_part_number(request.POST.get(f"{prefix}-part_number"))
    context["can_reuse"] = not request.POST.get("_quote")  # tahrirlash sahifasida yangi shakl ochilmaydi
    if len(typed) >= 4 and typed != clean_part_number(item.part_number):
        context["price_history"] = inquiry_services.price_history(item, typed)
    # Hisob uchun faqat narxga oid maydonlar kerak — boshqa maydonlar xatosini e'tiborsiz qoldiramiz.
    # Saqlash ham aynan shu maydonlardan (`_calc_quote`) hisoblaydi — preview va saqlangan narx bir xil.
    form.is_valid()
    data = getattr(form, "cleaned_data", {})
    # Narxga oid maydonda yozilgan, lekin tushunilmagan qiymat bo'lsa — jimgina tashlab yubormasdan ko'rsatamiz
    field_errors = []
    for name in PRICE_FIELDS:
        raw = (request.POST.get(f"{prefix}-{name}") or "").strip()
        if raw and name in form.errors:
            label = form.fields[name].label
            field_errors += [f"{label}: {error}" for error in form.errors[name]]
    if field_errors:
        context["field_errors"] = field_errors
        return render(request, "manager/partials/price_preview.html", context)
    cost = data.get("cost")
    currency = data.get("currency")
    if not cost or not currency:
        context["empty"] = True
        return render(request, "manager/partials/price_preview.html", context)
    result, error = _calc_quote(data, item)
    if error:
        context["error"] = error
        return render(request, "manager/partials/price_preview.html", context)
    rate_obj = CurrencyRate.latest_obj(currency) if currency != Currency.UZS else None
    if rate_obj is not None:
        context["rate_date"] = rate_obj.date
        context["rate_stale"] = rate_obj.date != timezone.localdate()
    calc = result["calc"]
    shipping = result["shipping"]
    sale_price = data.get("sale_price") or calc.sale_price
    unit_profit = sale_price - calc.cost_uzs
    line_total = sale_price * item.quantity
    goods_profit = unit_profit * item.quantity
    method = data.get("shipping_method") or ""
    context.update({
        "result": result,
        "calc": calc,
        "shipping": shipping,
        "shipping_method": method,
        "shipping_method_label": Quote.ShippingMethod(method).label if method in Quote.ShippingMethod.values else "",
        "currency": currency,
        "sale_price": sale_price,
        "overridden": bool(data.get("sale_price")),
        "unit_profit": unit_profit,
        "line_total": line_total,
        "goods_profit": goods_profit,
        "customer_total": line_total + shipping.price,
        "profit_total": goods_profit + shipping.profit,
    })
    # Butun so'rov bo'yicha oldindan to'lov: shu variant + boshqa qismlarning eng arzon (mijoz summasi bo'yicha)
    # varianti. Oldindan to'lov qoidasi buyurtmadagi bilan bir xil (standart: faqat tovar summasidan).
    exclude_quote = request.POST.get("_quote")
    goods_total, shipping_total = line_total, shipping.price
    for other in item.inquiry.items.exclude(pk=item.pk).prefetch_related("quotes"):
        options = [q for q in other.quotes.all() if str(q.pk) != exclude_quote]
        if options:
            cheapest = min(options, key=lambda q: (q.sale_price * other.quantity + q.shipping_price, q.pk))
            goods_total += cheapest.sale_price * other.quantity
            shipping_total += cheapest.shipping_price
    percent, advance = order_services.advance_terms(goods_total, shipping_total)
    context.update({
        "goods_total": goods_total, "shipping_total": shipping_total, "request_total": goods_total + shipping_total,
        "advance_percent": percent, "advance_amount": advance,
    })
    return render(request, "manager/partials/price_preview.html", context)


PRICE_FIELDS = (
    "cost", "currency", "markup_percent", "sale_price", "supplier", "weight_kg", "shipping_cost", "shipping_price",
)


# --- Shaxsiy fayllar (texpasport, qism rasmlari) ------------------------------------------

PRIVATE_FILES = {
    # tur → (model, maydon)
    "registration": (Inquiry, "registration_photo"),
    "item": (InquiryItem, "photo"),
    "return": (ReturnRequest, "photo"),
    "receipt": (PaymentClaim, "receipt"),  # QR to'lov cheki
}


@staff_required
def private_file(request, kind, pk):
    """Shaxsiy rasm faqat xodimga, model yozuvi orqali beriladi (yo'l foydalanuvchidan olinmaydi)."""
    if kind not in PRIVATE_FILES:
        raise Http404
    model, field = PRIVATE_FILES[kind]
    obj = get_object_or_404(model, pk=pk)
    file = getattr(obj, field)
    if not file or not file.name:
        raise Http404
    storage = file.storage
    try:
        if not storage.exists(file.name):
            raise Http404
        handle = storage.open(file.name, "rb")
    except (SuspiciousFileOperation, OSError, ValueError):
        raise Http404 from None
    content_type = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
    response = FileResponse(handle, content_type=content_type)
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Disposition"] = "inline"
    return response


# --- Buyurtmalar ------------------------------------------------------------------------


@staff_required
def order_list(request):
    group = request.GET.get("status", "active")
    if group not in ORDER_GROUPS:
        group = "active"
    q = request.GET.get("q", "").strip()
    qs = Order.objects.select_related("customer", "region", "inquiry")
    statuses = ORDER_GROUPS[group]
    if statuses is not None:
        qs = qs.filter(status__in=statuses)
    if q:
        cond = (
            Q(number__icontains=q) | Q(customer__name__icontains=q) | Q(customer__phone__icontains=q)
            | Q(inquiry__number__icontains=q) | Q(items__name__icontains=q) | Q(items__part_number__icontains=q)
            | Q(inquiry__vin__icontains=q.replace(" ", ""))
        )
        digits = "".join(ch for ch in q if ch.isdigit())
        if len(digits) >= 4:
            cond |= Q(customer__phone__contains=digits[-9:])
        qs = qs.filter(cond).distinct()
    returns_only = request.GET.get("returns") == "1"
    if returns_only:
        # Qaror yoki pul qaytarishni kutayotgan qaytarish / bekor qilishlar
        qs = qs.filter(
            Q(items__returns__status__in=[ReturnRequest.Status.REQUESTED, ReturnRequest.Status.APPROVED])
            | Q(cancellation__refunded_at__isnull=True, cancellation__refund_amount__gt=0)
        ).distinct()
    paid = (
        Payment.objects.filter(
            order=OuterRef("pk"), status=Payment.Status.CONFIRMED,
            kind__in=[Payment.Kind.ADVANCE, Payment.Kind.REMAINING],
        ).values("order").annotate(s=Sum("amount")).values("s")
    )
    qs = qs.annotate(paid_sum=Coalesce(Subquery(paid), Value(0), output_field=BigIntegerField()))
    qs = qs.order_by("-created_at")
    page, querystring = _paginate(request, qs)
    for order in page:
        if order.status == Order.Status.AWAITING_ADVANCE:
            order.due_now = max(0, order.advance_amount - order.paid_sum)
        elif order.is_active and order.status != Order.Status.AWAITING_CONFIRMATION:
            order.due_now = max(0, order.total - order.paid_sum)
        else:
            order.due_now = 0
    chips = [(key, _group_label(key)) for key in ORDER_GROUPS]
    return render(request, "manager/order_list.html", {
        "page": page,
        "querystring": querystring,
        "status": group,
        "status_chips": chips,
        "returns_only": returns_only,
        "q": q,
        "nav": "orders",
    })


def _order_queryset():
    return Order.objects.select_related(
        "customer", "customer__region", "region", "inquiry", "cancellation", "cancellation__created_by"
    ).prefetch_related(
        Prefetch("items", queryset=OrderItem.objects.select_related("part", "quote", "quote__supplier")),
        Prefetch("payments", queryset=Payment.objects.select_related("created_by")),
        Prefetch("status_logs", queryset=OrderStatusLog.objects.select_related("changed_by")),
        "shipments",
        Prefetch("items__returns", queryset=ReturnRequest.objects.select_related("decided_by")),
    )


@staff_required
def order_detail(request, pk):
    order = get_object_or_404(_order_queryset(), pk=pk)
    items = list(order.items.all())
    profit = 0
    for item in items:
        profit += item.profit  # tovar + olib kelish foydasi (ichki)
        item.available_return = item.quantity - sum(
            r.quantity for r in item.returns.all() if r.status != ReturnRequest.Status.REJECTED
        )
    returns = [r for item in items for r in item.returns.all()]
    to_confirm = order.status == Order.Status.AWAITING_CONFIRMATION
    # Buyurtmani va oldindan to'lovni tasdiqlashning o'z shakli bor
    transitions = [] if to_confirm else [
        s for s in order.allowed_transitions() if s != Order.Status.ADVANCE_RECEIVED
    ]
    try:
        cancellation = order.cancellation
    except OrderCancellation.DoesNotExist:
        cancellation = None
    is_awaiting = order.status == Order.Status.AWAITING_ADVANCE
    expected = None
    if is_awaiting:
        # Tasdiqlashdan oldingi barcha mijoz to'lovlari oldindan to'lov hisoblanadi (servis bilan bir xil)
        last = [
            p for p in order.payments.all()
            if p.kind in order_services.CUSTOMER_PAYMENT_KINDS and p.status == Payment.Status.CONFIRMED
        ]
        start = max((p.paid_at for p in last), default=timezone.localdate())
        expected = {"start": start, "range": order_services.expected_range(order, start)}
    payment_initial = {
        "kind": Payment.Kind.ADVANCE if is_awaiting else Payment.Kind.REMAINING,
        "amount": (
            max(order.advance_due, order.planned_advance - order.amount_paid) if is_awaiting else order.balance_due
        ) or None,
        "paid_at": timezone.localdate(),
        "method": Payment.Method.CARD_TRANSFER,
    }
    can_ship = Order.Status.SHIPPED_TO_REGION in order.allowed_transitions()
    shipment_allowed = _shipment_allowed(order)
    shipment_initial = {
        "method": Shipment.Method.PICKUP if order.delivery_method == Order.DeliveryMethod.PICKUP else
        Shipment.Method.TAXI if order.delivery_method == Order.DeliveryMethod.TAXI else Shipment.Method.COURIER,
        "sent_at": timezone.localtime().replace(second=0, microsecond=0),
        "set_shipped": can_ship,
    }
    public_url = _public_url(order)
    claims = list(order.payment_claims.select_related("payment", "decided_by", "qr").order_by("-created_at"))
    # Ekranda bitta asosiy (to'q sariq) tugma (§3.1): tasdiq kutayotgan to'lov xabari → to'lovni yozish (avans
    # to'lanmagan) → avansni tasdiqlash → keyingi holat. Qolganlari ikkilamchi
    first_pending = next((claim for claim in claims if claim.status == PaymentClaim.Status.PENDING), None)
    if to_confirm:
        primary_action = "confirm"
    elif first_pending:
        primary_action = "claim"
    elif is_awaiting and order.advance_due:
        primary_action = "payment"
    elif is_awaiting:
        primary_action = "advance"
    else:
        primary_action = "status"
    return render(request, "manager/order_detail.html", {
        "order": order,
        "claims": claims,
        "primary_action": primary_action,
        "primary_claim_pk": first_pending.pk if first_pending else None,
        # Tasdiq kutayotgan "To'ladim" xabarlari — bor bo'lsa bekor qilish tugmasi o'chiq (servis ham rad etadi)
        "pending_claims": sum(1 for claim in claims if claim.status == PaymentClaim.Status.PENDING),
        "customer": order.customer,
        "items": items,
        "profit": profit,
        "returns": returns,
        "transitions": transitions,
        "cancellation": cancellation,
        "is_awaiting": is_awaiting,
        "to_confirm": to_confirm,
        "can_change_percent": is_awaiting and order_services.advance_is_open(order),
        "percent_form": forms.AdvancePercentForm(initial={"percent": order.advance_percent}),
        "percent_options": _percent_options(),
        "percent_base": order_services.advance_base(order),
        "expected": expected,
        "payment_form": forms.PaymentForm(initial=payment_initial),
        "advance_form": forms.ConfirmAdvanceForm(initial={"paid_on": expected["start"] if expected else None}),
        "delivery_form": forms.DeliveryFeeForm(initial={"delivery_fee": order.delivery_fee}),
        "shipment_form": forms.ShipmentForm(initial=shipment_initial),
        "can_ship": can_ship,
        "shipment_allowed": shipment_allowed,
        "void_form": forms.PaymentVoidForm(),
        "is_admin": getattr(request.user, "is_admin_role", False),
        "brand_suggestions": _brand_suggestions() if order.status in (
            Order.Status.COMPLETED, Order.Status.RETURNED) else [],
        "cancel_form": forms.CancellationForm(),
        "cancel_open": request.GET.get("cancel") == "1",
        "refund_form": forms.RefundForm(),
        "return_reasons": ReturnRequest.Reason.choices,
        "payment_methods": Payment.Method.choices,
        "note_form": forms.NoteForm(initial={"manager_note": order.manager_note}),
        "public_url": public_url,
        "share_url": _share_url(public_url, _("Order %(number)s") % {"number": order.number}),
        "is_completed": order.status == Order.Status.COMPLETED,
        "nav": "orders",
    })


def _percent_options() -> list[int]:
    """Tez tanlash tugmalari: sozlamadagi ikki foiz va to'liq oldindan to'lov."""
    biz = BusinessSettings.get()
    return sorted({biz.advance_percent_low, biz.advance_percent_high, 100})


# Jo'natish yozuvi faqat qism O'zbekistonga yetib kelgandan keyin ma'noli
SHIPMENT_STATUSES = {Order.Status.ARRIVED, Order.Status.SHIPPED_TO_REGION, Order.Status.READY_FOR_PICKUP}


def _shipment_allowed(order) -> bool:
    return order.status in SHIPMENT_STATUSES or (
        order.status == Order.Status.ADVANCE_RECEIVED and order.is_from_stock
    )


def _order_redirect(order, anchor=""):
    return redirect(reverse("manager:order", kwargs={"pk": order.pk}) + (f"#{anchor}" if anchor else ""))


@staff_required
@require_POST
def order_transition(request, pk):
    order = get_object_or_404(Order, pk=pk)
    form = forms.TransitionForm(request.POST)
    if not form.is_valid():
        _form_errors(request, form)
        return _order_redirect(order)
    try:
        order = order_services.change_status(
            order, form.cleaned_data["status"], user=request.user, note=form.cleaned_data["note"].strip()
        )
    except ValidationError as exc:
        _error_messages(request, exc)
    else:
        messages.success(request, _("Status: %(status)s") % {"status": order.get_status_display()})
    return _order_redirect(order)


@staff_required
@require_POST
def order_confirm(request, pk):
    """Mijoz yuborgan buyurtmani tasdiqlash; oldindan to'lov foizi shu yerda o'zgartirilishi mumkin."""
    order = get_object_or_404(Order, pk=pk)
    form = forms.AdvancePercentForm(request.POST)
    if not form.is_valid():
        _form_errors(request, form)
        return _order_redirect(order)
    try:
        order = order_services.confirm_order(order, user=request.user, percent=form.cleaned_data["percent"])
    except ValidationError as exc:
        _error_messages(request, exc)
    else:
        messages.success(request, _("Order confirmed. Advance payment: %(percent)s%% = %(amount)s so'm.") % {
            "percent": order.advance_percent, "amount": format_amount(order.advance_amount)})
    return _order_redirect(order)


@staff_required
@require_POST
def order_advance_percent(request, pk):
    """Tasdiqlangan buyurtmada foizni tuzatish — mijoz hali hech narsa to'lamagan bo'lsa."""
    order = get_object_or_404(Order, pk=pk)
    form = forms.AdvancePercentForm(request.POST)
    if not form.is_valid():
        _form_errors(request, form)
        return _order_redirect(order)
    try:
        order, changed = order_services.set_advance_percent(order, form.cleaned_data["percent"])
    except ValidationError as exc:
        _error_messages(request, exc)
    else:
        if changed:
            messages.success(request, _("Advance payment changed: %(percent)s%% = %(amount)s so'm.") % {
                "percent": order.advance_percent, "amount": format_amount(order.advance_amount)})
        else:
            messages.info(request, _("The percentage has not changed."))
    return _order_redirect(order)


@staff_required
@require_POST
def order_payment(request, pk):
    order = get_object_or_404(Order, pk=pk)
    form = forms.PaymentForm(request.POST)
    if not form.is_valid():
        _form_errors(request, form)
        return _order_redirect(order, "payments")
    data = form.cleaned_data
    kind = data["kind"]
    if order.status == Order.Status.AWAITING_ADVANCE:
        # Tasdiqlashdan oldin har qanday to'lov — oldindan to'lov
        kind = Payment.Kind.ADVANCE
    try:
        order_services.record_payment(
            order, kind, data["amount"], data["method"], user=request.user, paid_at=data["paid_at"],
            allow_overpayment=data["allow_overpayment"],
            transaction_id=data["transaction_id"], fiscal_receipt=data["fiscal_receipt"], note=data["note"],
        )
    except ValidationError as exc:
        _error_messages(request, exc)
    else:
        messages.success(request, _("Payment recorded."))
    return _order_redirect(order, "payments")


@staff_required
@require_POST
def payment_void(request, pk):
    """Xato yozilgan to'lovni bekor qilish (sabab bilan; yozuv o'chirilmaydi)."""
    payment = get_object_or_404(Payment.objects.select_related("order"), pk=pk)
    order = payment.order
    form = forms.PaymentVoidForm(request.POST)
    if not form.is_valid():
        _form_errors(request, form)
        return _order_redirect(order, "payments")
    try:
        order_services.void_payment(payment, form.cleaned_data["reason"], user=request.user)
    except ValidationError as exc:
        _error_messages(request, exc)
    else:
        old_status = order.status
        order.refresh_from_db()
        messages.success(request, _("Payment cancelled."))
        if order.status != old_status:
            messages.info(request, _("The order is back to “%(status)s”. To cancel the order itself, use “Cancel order”.")
                          % {"status": order.get_status_display()})
        elif order.status != Order.Status.AWAITING_ADVANCE:
            messages.warning(request, _("The order status has not changed. Balance due: %(amount)s so'm.")
                             % {"amount": format_amount(order.balance_due)})
    return _order_redirect(order, "payments")


@staff_required
@require_POST
def order_confirm_advance(request, pk):
    order = get_object_or_404(Order, pk=pk)
    form = forms.ConfirmAdvanceForm(request.POST)
    if not form.is_valid():
        _form_errors(request, form)
        return _order_redirect(order)
    try:
        order = order_services.confirm_advance(
            order, user=request.user, paid_on=form.cleaned_data["paid_on"],
            allow_partial=form.cleaned_data["allow_partial"],
        )
    except ValidationError as exc:
        _error_messages(request, exc)
    else:
        messages.success(request, _("Advance payment confirmed. Expected: %(from)s – %(to)s.") % {
            "from": order.expected_from.strftime("%d.%m.%Y"), "to": order.expected_to.strftime("%d.%m.%Y"),
        })
    return _order_redirect(order)


@staff_required
@require_POST
def order_delivery_fee(request, pk):
    """Viloyatga yetkazish narxi (docs/03 §3.6): har qanday faol buyurtmada kiritiladi (taksi / kuryer narxi
    odatda qism kelganda ma'lum bo'ladi) — jami va qolgan qarz qayta hisoblanadi, oldindan to'lov o'zgarmaydi.
    Buyurtma qatori servisda qulflanadi (parallel to'lov tasdig'i bilan to'qnashmasin)."""
    order = get_object_or_404(Order, pk=pk)
    form = forms.DeliveryFeeForm(request.POST)
    if not form.is_valid():
        _form_errors(request, form)
        return _order_redirect(order)
    try:
        order, advance_changed = order_services.set_delivery_fee(order, form.cleaned_data["delivery_fee"])
    except ValidationError as exc:
        _error_messages(request, exc)
        return _order_redirect(order)
    messages.success(request, _("Delivery fee saved. Total: %(total)s so'm.") % {
        "total": format_amount(order.total)})
    if advance_changed:
        messages.warning(request, _("Advance payment recalculated: %(percent)s%% = %(amount)s so'm.") % {
            "percent": order.advance_percent, "amount": format_amount(order.advance_amount)})
    return _order_redirect(order)


@staff_required
@require_POST
def order_shipment(request, pk):
    order = get_object_or_404(Order, pk=pk)
    if not _shipment_allowed(order):
        messages.error(request, _("A shipment can be recorded only after the part has arrived."))
        return _order_redirect(order, "shipment")
    form = forms.ShipmentForm(request.POST)
    if not form.is_valid():
        _form_errors(request, form)
        return _order_redirect(order, "shipment")
    shipment = form.save(commit=False)
    shipment.order = order
    shipment.save()
    messages.success(request, _("Shipment saved."))
    if (
        form.cleaned_data["set_shipped"]
        and shipment.method != Shipment.Method.PICKUP
        and Order.Status.SHIPPED_TO_REGION in order.allowed_transitions()
    ):
        note = " · ".join(x for x in (shipment.carrier_name, shipment.carrier_phone, shipment.vehicle_plate) if x)
        try:
            order_services.change_status(order, Order.Status.SHIPPED_TO_REGION, user=request.user, note=note)
        except ValidationError as exc:
            _error_messages(request, exc)
        else:
            messages.success(request, _("Status: %(status)s") % {"status": Order.Status.SHIPPED_TO_REGION.label})
    return _order_redirect(order, "shipment")


@staff_required
@require_POST
def order_cancel_preview(request, pk):
    """HTMX: bekor qilishda qaytariladigan summani hisoblab ko'rsatadi."""
    order = get_object_or_404(Order, pk=pk)
    form = forms.CancellationForm(request.POST)
    form.is_valid()
    data = getattr(form, "cleaned_data", {})
    calc = order_services.calculate_cancellation(
        order, data.get("travel_costs") or 0, bool(data.get("initiated_by_customer"))
    )
    return render(request, "manager/partials/cancel_preview.html", {"calc": calc, "order": order})


@staff_required
@require_POST
def order_cancel(request, pk):
    order = get_object_or_404(Order, pk=pk)
    form = forms.CancellationForm(request.POST)
    if not form.is_valid():
        _form_errors(request, form)
        return redirect(reverse("manager:order", kwargs={"pk": order.pk}) + "?cancel=1#cancel")  # bo'lim ochiq qoladi
    data = form.cleaned_data
    try:
        cancellation = order_services.cancel_order(
            order, data["reason"], data["travel_costs"], user=request.user,
            customer_initiated=data["initiated_by_customer"],
        )
    except ValidationError as exc:
        _error_messages(request, exc)
    else:
        messages.success(request, _("Order cancelled. To refund: %(amount)s so'm.") % {
            "amount": f"{cancellation.refund_amount:,}".replace(",", " ")})
    return _order_redirect(order, "cancel")


@staff_required
@require_POST
def order_cancel_refunded(request, pk):
    order = get_object_or_404(Order.objects.select_related("cancellation"), pk=pk)
    try:
        cancellation = order.cancellation
    except OrderCancellation.DoesNotExist:
        raise Http404 from None
    form = forms.RefundForm(request.POST)
    if not form.is_valid():
        _form_errors(request, form)
        return _order_redirect(order, "cancel")
    try:
        order_services.mark_cancellation_refunded(cancellation, form.cleaned_data["method"], user=request.user)
    except ValidationError as exc:
        _error_messages(request, exc)
    else:
        messages.success(request, _("Refund recorded."))
    return _order_redirect(order, "cancel")


@staff_required
@require_POST
def return_create(request, pk):
    order = get_object_or_404(Order, pk=pk)
    form = forms.ReturnCreateForm(request.POST)
    if not form.is_valid():
        _form_errors(request, form)
        return _order_redirect(order, "returns")
    data = form.cleaned_data
    item = get_object_or_404(OrderItem, pk=data["item"], order=order)
    try:
        order_services.create_return_request(
            item, data["quantity"], data["reason"], description=data["description"], by_manager=True
        )
    except ValidationError as exc:
        _error_messages(request, exc)
    else:
        messages.success(request, _("Return request created."))
    return _order_redirect(order, "returns")


@staff_required
@require_POST
def return_decide(request, pk):
    ret = get_object_or_404(ReturnRequest.objects.select_related("order_item", "order_item__order"), pk=pk)
    order = ret.order_item.order
    form = forms.ReturnDecideForm(request.POST)
    if not form.is_valid():
        _form_errors(request, form)
        return _order_redirect(order, "returns")
    data = form.cleaned_data
    approve = data["decision"] == "approve"
    try:
        ret = order_services.decide_return(ret, approve, reason=data["reason"], user=request.user, note=data["note"])
    except ValidationError as exc:
        _error_messages(request, exc)
    else:
        if approve:
            messages.success(request, _("Return approved. To refund: %(amount)s so'm.") % {
                "amount": f"{ret.refund_amount:,}".replace(",", " ")})
        else:
            messages.success(request, _("Return rejected."))
    return _order_redirect(order, "returns")


@staff_required
@require_POST
def return_refunded(request, pk):
    ret = get_object_or_404(ReturnRequest.objects.select_related("order_item", "order_item__order"), pk=pk)
    order = ret.order_item.order
    form = forms.RefundForm(request.POST)
    if not form.is_valid():
        _form_errors(request, form)
        return _order_redirect(order, "returns")
    try:
        order_services.mark_return_refunded(ret, form.cleaned_data["method"], user=request.user)
    except ValidationError as exc:
        _error_messages(request, exc)
    else:
        messages.success(request, _("Refund recorded."))
    return _order_redirect(order, "returns")


@staff_required
@require_POST
def item_to_catalog(request, pk):
    item = get_object_or_404(
        OrderItem.objects.select_related("order", "order__inquiry", "quote", "quote__item"), pk=pk
    )
    if item.order.status not in (Order.Status.COMPLETED, Order.Status.RETURNED):
        messages.error(request, _("Only parts from completed orders can be added to the catalog."))
        return _order_redirect(item.order, "items")
    form = forms.CatalogItemForm(request.POST)
    form.is_valid()
    data = getattr(form, "cleaned_data", {})
    try:
        part = order_services.add_item_to_catalog(
            item, brand_name=data.get("brand_name") or "", part_number=data.get("part_number") or ""
        )
    except ValidationError as exc:
        _error_messages(request, exc)
    else:
        messages.success(request, _("Added to the catalog: %(part)s") % {"part": f"{part.brand.name} {part.number}"})
    return _order_redirect(item.order, "items")


@staff_required
@require_POST
def order_note(request, pk):
    order = get_object_or_404(Order, pk=pk)
    form = forms.NoteForm(request.POST)
    if form.is_valid():
        order.manager_note = form.cleaned_data["manager_note"]
        order.save(update_fields=["manager_note", "updated_at"])
        messages.success(request, _("Note saved."))
    return _order_redirect(order, "note")


# --- Bayramlar -----------------------------------------------------------------------------


@staff_required
def holidays(request):
    form = forms.HolidayForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            name = form.cleaned_data["name"].strip()
            date = form.cleaned_data["date"]
            Holiday.objects.create(
                date=date,
                name=name,
                name_uz=name,
                name_uz_cyrl=latin_to_cyrillic(name),
                name_ru=name,
                name_en=name,
            )
            messages.success(request, _("Holiday added."))
            _warn_open_orders_dates(request, date)
            return redirect("manager:holidays")
        _form_errors(request, form)
    today = timezone.localdate()
    # O'tgan bayramlar: yil bo'yicha filtr (standart — joriy yil), "all" — hammasi
    years = sorted(
        {d.year for d in Holiday.objects.filter(date__lt=today).values_list("date", flat=True)}, reverse=True
    )
    year = request.GET.get("year") or str(today.year)
    past = Holiday.objects.filter(date__lt=today).order_by("-date")
    if year != "all":
        try:
            year_value = int(year)
        except ValueError:
            year_value, year = today.year, str(today.year)
        past = past.filter(date__year=year_value)
    return render(request, "manager/holidays.html", {
        "form": form,
        "upcoming": Holiday.objects.filter(date__gte=today),
        "past": past,
        "years": years,
        "year": year,
        "show_past": "year" in request.GET,
        "nav": "more",
    })


def _warn_open_orders_dates(request, date):
    """Bayram o'zgarsa mavjud buyurtmalarning kutilayotgan sanasi avtomatik qayta hisoblanmaydi — ogohlantiramiz."""
    count = Order.objects.filter(
        status__in=ORDER_GROUPS["active"], expected_from__lte=date, expected_to__gte=date
    ).count()
    if count:
        messages.warning(
            request,
            _("Expected dates of %(count)s open orders include this day; they are not recalculated automatically.")
            % {"count": count},
        )


@staff_required
@require_POST
def holiday_delete(request, pk):
    holiday = get_object_or_404(Holiday, pk=pk)
    date = holiday.date
    holiday.delete()
    messages.success(request, _("Holiday deleted."))
    _warn_open_orders_dates(request, date)
    back = request.POST.get("year")
    url = reverse("manager:holidays")
    if back and (back == "all" or back.isdigit()):
        url += f"?year={back}#past"
    return redirect(url)


# --- Valyuta kurslari -------------------------------------------------------------------------


@staff_required
def rates(request):
    form = forms.RateForm(request.POST or None, initial={"date": timezone.localdate()})
    if request.method == "POST":
        if form.is_valid():
            rate = form.save()
            messages.success(request, _("Rate saved: %(currency)s = %(rate)s so'm.") % {
                "currency": rate.currency, "rate": format_decimal(rate.rate)})
            return redirect("manager:rates")
        _form_errors(request, form)
    today = timezone.localdate()
    latest = []
    for code, label in Currency.choices:
        if code == Currency.UZS:
            continue
        obj = CurrencyRate.latest_obj(code)  # narx hisobida ishlatiladigan kurs (kelajak sanasi hisobga olinmaydi)
        latest.append({"code": code, "obj": obj, "stale": obj is None or obj.date != today})
    return render(request, "manager/rates.html", {
        "form": form,
        "latest": latest,
        "recent": CurrencyRate.objects.order_by("-date", "currency")[:30],
        "today": today,
        "nav": "more",
    })


@staff_required
@require_POST
def rate_delete(request, pk):
    """Xato kiritilgan kursni o'chirish. Mavjud variantlarda kurs o'zida saqlangan — ularga ta'sir qilmaydi."""
    rate = get_object_or_404(CurrencyRate, pk=pk)
    rate.delete()
    messages.success(request, _("Rate deleted."))
    return redirect("manager:rates")
