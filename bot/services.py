"""Botning barcha ORM mantig'i — oddiy sinxron funksiyalar.

Handlerlar bularni `asgiref.sync.sync_to_async` orqali chaqiradi; testlar esa to'g'ridan-to'g'ri
pytest-django bilan chaqiradi. Bu yerda aiogram import qilinmaydi.

Matnlar Django gettext orqali (msgid — inglizcha). Faol til handler middleware'ida
`translation.override(lang)` bilan o'rnatiladi.
"""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass, field

from apps.core.models import BusinessSettings, Region
from apps.core.utils import is_valid_vin, normalize_phone, normalize_vin
from apps.customers.models import Customer, TelegramLoginToken
from apps.inquiries.models import Channel, Inquiry, Quote
from apps.inquiries.services import (
    change_inquiry_status,
    create_inquiry,
    get_or_create_customer,
    send_quotes,
)
from apps.orders.models import Order
from apps.vehicles.models import Make
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.urls import NoReverseMatch, reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _

logger = logging.getLogger(__name__)

LANGUAGE_CODES = [code for code, _name in settings.LANGUAGES]
# Til tanlash tugmalari (o'z tilida yoziladi, tarjima qilinmaydi)
LANGUAGE_LABELS = {"uz": "O‘zbekcha", "uz-cyrl": "Ўзбекча", "ru": "Русский", "en": "English"}
LANG_CACHE_KEY = "bot:lang:{}"
LANG_CACHE_TIMEOUT = 60 * 60 * 24 * 365
PRIVACY_PAGE_SLUG = "privacy"

MAX_ITEMS = 20
MAX_TEXT = 255
NUMBER_RE = re.compile(r"\b([ZBzb])\s*-?\s*(\d{4})\s*-?\s*(\d{1,6})\b")
_QTY_RE = re.compile(r"^(?P<name>.+?)\s*(?:[x×х*]\s*(?P<q1>\d{1,3})|[-–—,]?\s*(?P<q2>\d{1,3})\s*(?:dona|шт|pcs|pc|дона)\.?)$", re.IGNORECASE)
_YEAR_RE = re.compile(r"\b(19[5-9]\d|20[0-4]\d)\b")

ORDER_FINAL_STATUSES = (Order.Status.COMPLETED, Order.Status.CANCELLED, Order.Status.RETURNED)


# --- Yordamchi ------------------------------------------------------------------------


def site_url(path: str) -> str:
    return settings.SITE_URL + path


def is_button_url(url: str) -> bool:
    """Telegram URL tugmasi localhost va IP manzillarni qabul qilmaydi — bunday holda havola matnda beriladi."""
    match = re.match(r"^https?://([^/:]+)", url or "")
    if not match:
        return False
    host = match.group(1).lower()
    return "." in host and not host.startswith("127.") and host != "localhost" and not host[-1].isdigit()


def public_url(obj, language: str) -> str:
    """So'rov yoki buyurtmaning ochiq sahifasi mijoz tilida (to'liq manzil)."""
    with translation.override(language or settings.LANGUAGE_CODE):
        return site_url(obj.get_public_url())


def privacy_url(language: str) -> str:
    with translation.override(language or settings.LANGUAGE_CODE):
        try:
            path = reverse("pages:page", kwargs={"slug": PRIVACY_PAGE_SLUG})
        except NoReverseMatch:
            path = f"/sahifa/{PRIVACY_PAGE_SLUG}/"
    return site_url(path)


def normalize_language(code: str | None) -> str:
    """Telegram `language_code` (masalan, "ru", "uz", "en-US") → sayt tili."""
    if not code:
        return settings.LANGUAGE_CODE
    code = code.lower()
    if code in LANGUAGE_CODES:
        return code
    base = code.split("-")[0]
    if base in LANGUAGE_CODES:
        return base
    return settings.LANGUAGE_CODE


def parse_number(text: str) -> str | None:
    """"z-2026-123" → "Z-2026-000123". Raqam topilmasa — None."""
    match = NUMBER_RE.search(text or "")
    if not match:
        return None
    prefix, year, value = match.groups()
    return f"{prefix.upper()}-{year}-{int(value):06d}"


def parse_part_lines(text: str) -> list[dict]:
    """Har bir qator — bitta qism. Oxirida "x2", "×2", "2 dona" bo'lsa — soni."""
    items = []
    for raw in (text or "").splitlines():
        line = raw.strip(" \t•-–—*·").strip()
        if not line:
            continue
        quantity = 1
        match = _QTY_RE.match(line)
        if match:
            quantity = int(match.group("q1") or match.group("q2") or 1)
            line = match.group("name").strip(" ,-–—")
        if line:
            items.append({"name": line[:MAX_TEXT], "quantity": max(1, min(quantity, 999)), "photo": ""})
    return items


# --- Til ------------------------------------------------------------------------------


def get_customer(telegram_id: int) -> Customer | None:
    return Customer.objects.filter(telegram_id=telegram_id).select_related("region").first()


def get_language(telegram_id: int) -> str | None:
    """Saqlangan til: avval mijoz yozuvidan, bo'lmasa keshdan (hali mijoz bo'lmagan foydalanuvchi)."""
    customer = Customer.objects.filter(telegram_id=telegram_id).only("language").first()
    if customer and customer.language in LANGUAGE_CODES:
        return customer.language
    lang = cache.get(LANG_CACHE_KEY.format(telegram_id))
    return lang if lang in LANGUAGE_CODES else None


def set_language(telegram_id: int, language: str) -> str:
    language = language if language in LANGUAGE_CODES else settings.LANGUAGE_CODE
    cache.set(LANG_CACHE_KEY.format(telegram_id), language, LANG_CACHE_TIMEOUT)
    Customer.objects.filter(telegram_id=telegram_id).update(language=language)
    return language


# --- Kontaktlar -----------------------------------------------------------------------


def business_contacts() -> dict:
    bs = BusinessSettings.get()
    return {
        "phone": bs.contact_phone,
        "telegram": bs.telegram_username,
        "instagram": bs.instagram_username,
        "hours": bs.working_hours,
        "site": settings.SITE_URL,
    }


# --- Saytga Telegram orqali kirish ---------------------------------------------------------


class LoginResult:
    OK = "ok"
    NOT_FOUND = "not_found"
    EXPIRED = "expired"
    USED = "used"
    MISMATCH = "mismatch"
    BAD_PHONE = "bad_phone"


def check_login_token(token: str) -> str:
    """Kontakt so'rashdan oldin tokenni tekshirish."""
    obj = TelegramLoginToken.objects.filter(token=token).first()
    if obj is None:
        return LoginResult.NOT_FOUND
    if obj.used_at:
        return LoginResult.USED
    if obj.is_expired:
        return LoginResult.EXPIRED
    return LoginResult.OK


@transaction.atomic
def confirm_login(
    token: str,
    telegram_id: int,
    contact_user_id: int | None,
    phone: str,
    name: str = "",
    username: str = "",
    language: str = "",
) -> tuple[str, Customer | None]:
    """Mijoz botda o'z kontaktini ulashdi → tokenni tasdiqlaymiz, sayt sahifasi mijozni kiritadi.

    Boshqa odamning (forward qilingan) kontakti qabul qilinmaydi.
    """
    if not contact_user_id or contact_user_id != telegram_id:
        return LoginResult.MISMATCH, None
    obj = TelegramLoginToken.objects.select_for_update().filter(token=token).first()
    if obj is None:
        return LoginResult.NOT_FOUND, None
    if obj.used_at:
        return LoginResult.USED, None
    if obj.is_expired:
        return LoginResult.EXPIRED, None
    phone = normalize_phone("+" + str(phone or "").lstrip("+"))
    if not phone:
        return LoginResult.BAD_PHONE, None
    customer = get_or_create_customer(
        phone=phone, name=name[:150], telegram_id=telegram_id, telegram_username=username or "", language=language
    )
    obj.customer = customer
    obj.confirmed_at = timezone.now()
    obj.save(update_fields=["customer", "confirmed_at"])
    return LoginResult.OK, customer


def save_verified_contact(telegram_id: int, contact_user_id: int | None, phone: str, name: str = "",
                          username: str = "", language: str = "") -> Customer | None:
    """Menyu tashqarisida ulashilgan o'z kontakti: mijoz yozuviga bog'laymiz."""
    if not contact_user_id or contact_user_id != telegram_id:
        return None
    phone = normalize_phone("+" + str(phone).lstrip("+"))
    if not phone:
        return None
    return get_or_create_customer(
        phone=phone, name=name[:150], telegram_id=telegram_id, telegram_username=username or "", language=language
    )


# --- Havola orqali bog'lash (inq_ / ord_) -------------------------------------------------


@dataclass
class RecordInfo:
    kind: str  # "inquiry" | "order"
    number: str
    status: str
    status_display: str
    url: str
    created_at: object = None
    extra: list = field(default_factory=list)


def _inquiry_info(inquiry: Inquiry, language: str) -> RecordInfo:
    with translation.override(language or settings.LANGUAGE_CODE):
        extra = []
        if inquiry.vehicle_label:
            extra.append(inquiry.vehicle_label)
        names = [item.name for item in inquiry.items.all()[:5]]
        if names:
            extra.append(", ".join(names))
        return RecordInfo(
            kind="inquiry",
            number=inquiry.number,
            status=inquiry.status,
            status_display=str(inquiry.get_status_display()),
            url=site_url(inquiry.get_public_url()),
            created_at=inquiry.created_at,
            extra=extra,
        )


def _order_info(order: Order, language: str) -> RecordInfo:
    from apps.core.utils import format_amount

    with translation.override(language or settings.LANGUAGE_CODE):
        extra = [_("Total: %(amount)s so'm") % {"amount": format_amount(order.total or order.goods_total)}]
        if order.expected_to and order.status not in ORDER_FINAL_STATUSES:
            extra.append(
                _("Expected by: %(date)s") % {"date": order.expected_to.strftime("%d.%m.%Y")}
            )
        return RecordInfo(
            kind="order",
            number=order.number,
            status=order.status,
            status_display=str(order.get_status_display()),
            url=site_url(order.get_public_url()),
            created_at=order.created_at,
            extra=extra,
        )


def _link_customer(customer: Customer, telegram_id: int, username: str, language: str) -> bool:
    """Mijozga Telegram ID ni bog'laydi (agar mijozda boshqa ID bo'lmasa va bu ID boshqa mijozniki bo'lmasa)."""
    if customer.telegram_id == telegram_id:
        return True
    if customer.telegram_id:
        return False
    if Customer.objects.filter(telegram_id=telegram_id).exclude(pk=customer.pk).exists():
        return False
    customer.telegram_id = telegram_id
    if username and not customer.telegram_username:
        customer.telegram_username = username
    fields = ["telegram_id", "telegram_username"]
    if language:
        customer.language = language
        fields.append("language")
    customer.save(update_fields=fields)
    return True


def link_by_token(kind: str, token: str, telegram_id: int, username: str = "", language: str = "") -> tuple[RecordInfo | None, bool]:
    """`inq_<token>` / `ord_<token>` havolasi: (yozuv ma'lumoti, bog'landimi)."""
    model = Inquiry if kind == "inquiry" else Order
    obj = model.objects.select_related("customer").filter(token=token).first()
    if obj is None:
        return None, False
    linked = _link_customer(obj.customer, telegram_id, username, language)
    lang = language or obj.customer.language
    info = _inquiry_info(obj, lang) if kind == "inquiry" else _order_info(obj, lang)
    return info, linked


# --- Mening buyurtmalarim -------------------------------------------------------------------


def list_customer_records(telegram_id: int, language: str = "", limit: int = 10) -> dict:
    """Mijozning ochiq so'rovlari va yakunlanmagan buyurtmalari (faqat shu Telegram akkauntiga bog'langan)."""
    customer = get_customer(telegram_id)
    if customer is None:
        return {"customer": None, "inquiries": [], "orders": []}
    lang = language or customer.language
    inquiries = (
        Inquiry.objects.filter(customer=customer, status__in=Inquiry.OPEN_STATUSES)
        .select_related("make", "model")
        .prefetch_related("items")
        .order_by("-created_at")[:limit]
    )
    orders = (
        Order.objects.filter(customer=customer).exclude(status__in=ORDER_FINAL_STATUSES).order_by("-created_at")[:limit]
    )
    return {
        "customer": customer,
        "inquiries": [_inquiry_info(i, lang) for i in inquiries],
        "orders": [_order_info(o, lang) for o in orders],
    }


def find_own_record(telegram_id: int, text: str, language: str = "") -> RecordInfo | None:
    """Yozilgan raqam bo'yicha holat — faqat shu mijozning o'z yozuvi bo'lsa."""
    number = parse_number(text)
    if not number:
        return None
    customer = get_customer(telegram_id)
    if customer is None:
        return None
    lang = language or customer.language
    if number.startswith("Z-"):
        inquiry = Inquiry.objects.filter(number=number, customer=customer).first()
        return _inquiry_info(inquiry, lang) if inquiry else None
    order = Order.objects.filter(number=number, customer=customer).first()
    return _order_info(order, lang) if order else None


# --- So'rov yaratish -----------------------------------------------------------------------


def validate_vin(text: str) -> str:
    """To'g'ri VIN/kuzov raqami bo'lsa — normallashtirilgan qiymat, aks holda bo'sh satr."""
    vin = normalize_vin(text)
    return vin if is_valid_vin(vin) else ""


def match_vehicle(text: str) -> dict:
    """"Toyota Land Cruiser 200 2015" → marka, model (ro'yxatda bo'lsa) va yil."""
    text = (text or "").strip()
    result = {"vehicle_text": text[:200], "make_id": None, "model_id": None, "year": None}
    year = _YEAR_RE.search(text)
    if year:
        result["year"] = int(year.group(1))
    low = f" {text.lower()} "
    makes = sorted(Make.objects.filter(is_active=True).values_list("id", "name"), key=lambda m: -len(m[1]))
    for make_id, name in makes:
        if f" {name.lower()} " in low:
            result["make_id"] = make_id
            make = Make.objects.get(pk=make_id)
            models_ = sorted(make.models.filter(is_active=True).values_list("id", "name"), key=lambda m: -len(m[1]))
            for model_id, model_name in models_:
                if f" {model_name.lower()} " in low:
                    result["model_id"] = model_id
                    break
            break
    return result


def active_regions(language: str = "") -> list[tuple[int, str]]:
    with translation.override(language or settings.LANGUAGE_CODE):
        return [(r.pk, r.name) for r in Region.objects.filter(is_active=True).order_by("sort_order", "name")]


def region_name(region_id, language: str = "") -> str:
    region = Region.objects.filter(pk=region_id).first() if region_id else None
    if region is None:
        return ""
    with translation.override(language or settings.LANGUAGE_CODE):
        return region.name


def known_contact(telegram_id: int) -> dict:
    """Ilgari saqlangan telefon va viloyat (so'rovda qayta so'ramaslik uchun)."""
    customer = get_customer(telegram_id)
    if customer is None:
        return {"phone": "", "name": "", "region_id": None}
    return {"phone": customer.phone or "", "name": customer.name, "region_id": customer.region_id}


def _resolve_customer(telegram_id: int, username: str, language: str, phone: str, name: str,
                      phone_verified: bool, region) -> Customer:
    """So'rov uchun mijoz yozuvini aniqlaydi.

    Xavfsizlik: qo'lda yozilgan (tasdiqlanmagan) telefon boshqa mijozga tegishli bo'lsa,
    bu Telegram akkaunt o'sha mijozga bog'lanmaydi — aks holda begona odam uning buyurtmalarini ko'rardi.
    """
    customer = get_customer(telegram_id)
    if customer is not None:
        changed = []
        if phone and not customer.phone and not Customer.objects.filter(phone=phone).exists():
            customer.phone = phone
            changed.append("phone")
        if name and not customer.name:
            customer.name = name[:150]
            changed.append("name")
        if region and not customer.region_id:
            customer.region = region
            changed.append("region")
        if language and customer.language != language:
            customer.language = language
            changed.append("language")
        if username and not customer.telegram_username:
            customer.telegram_username = username
            changed.append("telegram_username")
        if not customer.consent_at:
            customer.consent_at = timezone.now()
            changed.append("consent_at")
        if changed:
            customer.save(update_fields=changed)
        return customer
    existing = Customer.objects.filter(phone=phone).first() if phone else None
    link_telegram = phone_verified or existing is None
    return get_or_create_customer(
        phone=phone,
        name=name[:150],
        region=region,
        language=language,
        telegram_id=telegram_id if link_telegram else None,
        telegram_username=username if link_telegram else "",
        consent=True,
    )


def _photo(content: bytes | None, prefix: str) -> ContentFile | None:
    if not content:
        return None
    return ContentFile(content, name=f"{prefix}-{uuid.uuid4().hex[:8]}.jpg")


def create_bot_inquiry(telegram_id: int, username: str, language: str, data: dict,
                       files: dict | None = None, notify: bool = True) -> Inquiry:
    """FSM'da yig'ilgan ma'lumotdan so'rov yaratadi.

    `data`: vin, vehicle_text, make_id, model_id, year, reg_photo (file_id), items [{name, quantity, photo}],
    phone, name, phone_verified, region_id, comment.
    `files`: {file_id: bytes} — handler Telegram'dan yuklab olgan rasmlar.
    """
    files = files or {}
    phone = normalize_phone(data.get("phone") or "")
    if not phone:
        raise ValidationError(_("Enter a valid phone number."))
    region = Region.objects.filter(pk=data.get("region_id"), is_active=True).first() if data.get("region_id") else None
    items = []
    for item in data.get("items") or []:
        name = (item.get("name") or "").strip()
        if not name:
            continue
        items.append(
            {
                "name": name,
                "quantity": item.get("quantity") or 1,
                "photo": _photo(files.get(item.get("photo") or ""), "part"),
            }
        )
    if not items:
        raise ValidationError(_("Add at least one part."))
    with transaction.atomic():
        customer = _resolve_customer(
            telegram_id, username, language, phone, data.get("name") or "", bool(data.get("phone_verified")), region
        )
        fields = {
            "language": language or customer.language,
            "contact_method": Inquiry.ContactMethod.TELEGRAM,
            "vin": validate_vin(data.get("vin") or ""),
            "vehicle_text": (data.get("vehicle_text") or "")[:200],
            "year": data.get("year") or None,
            "customer_comment": (data.get("comment") or "")[:2000],
        }
        if customer.phone != phone:
            # Mijoz yozuvidagi raqamdan farqli raqam yozilgan — menejer ko'rishi uchun izohga qo'shamiz
            note = _("Contact phone for this request: %(phone)s") % {"phone": phone}
            fields["customer_comment"] = "\n".join(x for x in (note, fields["customer_comment"]) if x)
        if region:
            fields["region"] = region
        if data.get("make_id"):
            make = Make.objects.filter(pk=data["make_id"]).first()
            if make:
                fields["make"] = make
                if data.get("model_id"):
                    model = make.models.filter(pk=data["model_id"]).first()
                    if model:
                        fields["model"] = model
                        fields["vehicle_type"] = model.vehicle_type
        reg = _photo(files.get(data.get("reg_photo") or ""), "registration")
        if reg:
            fields["registration_photo"] = reg
        # Mijozga "so'rov qabul qilindi" xabarini bot o'zi darhol yuboradi (takror bo'lmasligi uchun
        # apps.notifications ning mijoz xabari ishlatilmaydi) — menejerlarga xabar alohida yuboriladi.
        inquiry = create_inquiry(customer, items, channel=Channel.TELEGRAM, notify=False, **fields)
        if notify:
            transaction.on_commit(lambda: _notify_managers_new(inquiry.pk))
        return inquiry


def _notify_managers_new(inquiry_id: int) -> None:
    from apps.notifications import services as notify

    try:
        inquiry = Inquiry.objects.select_related("customer", "region", "make", "model").get(pk=inquiry_id)
        with translation.override(settings.LANGUAGE_CODE):
            notify.notify_managers(
                notify._inquiry_manager_text(inquiry, _("🆕 New request")), notify.inquiry_manager_buttons(inquiry)
            )
    except Exception:  # noqa: BLE001 — xabar xatosi so'rovni buzmasligi kerak
        logger.exception("Menejerlarga yangi so'rov xabari yuborilmadi")


# --- Aniqlashtirishga javob ----------------------------------------------------------------


def append_customer_reply(telegram_id: int, replied_text: str, text: str) -> Inquiry | None:
    """Mijoz "aniqlik kerak" xabariga javob berdi → so'rov izohiga qo'shamiz va menejerlarga xabar beramiz."""
    number = parse_number(replied_text)
    text = (text or "").strip()
    if not number or not number.startswith("Z-") or not text:
        return None
    inquiry = Inquiry.objects.filter(number=number, customer__telegram_id=telegram_id).first()
    if inquiry is None or not inquiry.is_open:
        return None
    stamp = timezone.localtime().strftime("%d.%m.%Y %H:%M")
    entry = f"[{stamp}] {text[:2000]}"
    inquiry.customer_comment = f"{inquiry.customer_comment}\n{entry}".strip() if inquiry.customer_comment else entry
    inquiry.save(update_fields=["customer_comment", "updated_at"])
    from apps.notifications import services as notify

    def send():
        try:
            with translation.override(settings.LANGUAGE_CODE):
                message = "\n".join(
                    [
                        "<b>" + notify._esc(_("💬 Customer reply: %(number)s") % {"number": inquiry.number}) + "</b>",
                        notify._esc(text[:2000]),
                    ]
                )
                notify.notify_managers(message, notify.inquiry_manager_buttons(inquiry))
        except Exception:  # noqa: BLE001
            logger.exception("Menejerlarga mijoz javobi yuborilmadi")

    transaction.on_commit(send)
    return inquiry


# --- Menejer ------------------------------------------------------------------------------


def get_manager(telegram_id: int):
    """Faol xodim (menejer yoki admin), Telegram ID si mos kelsa."""
    User = get_user_model()
    return User.objects.filter(telegram_id=telegram_id, is_active=True, is_staff=True).first()


MANAGER_ACTIONS = ("in_review", "needs_info", "quoted", "not_found")


@dataclass
class ActionResult:
    ok: bool
    message: str
    inquiry: Inquiry | None = None


def manager_action(telegram_id: int, inquiry_id: int, action: str, message: str = "") -> ActionResult:
    """Menejer tugmasi: holatni o'zgartirish yoki narxlarni mijozga yuborish."""
    user = get_manager(telegram_id)
    if user is None:
        return ActionResult(False, _("Access denied."))
    if action not in MANAGER_ACTIONS:
        return ActionResult(False, _("Unknown action."))
    inquiry = Inquiry.objects.select_related("customer").filter(pk=inquiry_id).first()
    if inquiry is None:
        return ActionResult(False, _("Request not found."))
    try:
        if action == "quoted":
            if not Quote.objects.filter(item__inquiry=inquiry).exists():
                return ActionResult(False, _("Add price options in the panel first."), inquiry)
            send_quotes(inquiry, user=user)
        else:
            if action == "needs_info" and not message.strip():
                return ActionResult(False, _("Write what needs to be clarified."), inquiry)
            change_inquiry_status(inquiry, action, user=user, message=message.strip())
    except ValidationError as exc:
        return ActionResult(False, " ".join(str(m) for m in exc.messages), inquiry)
    inquiry.refresh_from_db()
    return ActionResult(
        True,
        _("%(number)s: %(status)s") % {"number": inquiry.number, "status": inquiry.get_status_display()},
        inquiry,
    )


def manager_can_act(telegram_id: int, inquiry_id: int) -> tuple[bool, str]:
    """needs_info uchun matn so'rashdan oldin tekshiruv."""
    if get_manager(telegram_id) is None:
        return False, _("Access denied.")
    inquiry = Inquiry.objects.filter(pk=inquiry_id).first()
    if inquiry is None:
        return False, _("Request not found.")
    if inquiry.status == Inquiry.Status.ACCEPTED:
        return False, _("The request has already become an order.")
    return True, inquiry.number


def latest_open_inquiries(limit: int = 10) -> list[Inquiry]:
    return list(
        Inquiry.objects.filter(status__in=(Inquiry.Status.NEW, Inquiry.Status.IN_REVIEW, Inquiry.Status.NEEDS_INFO))
        .select_related("customer", "make", "model")
        .prefetch_related("items")
        .order_by("-created_at")[:limit]
    )


def inquiry_card(inquiry_id: int) -> tuple[str, list] | None:
    """Menejer uchun so'rov kartasi (Django xabarlari bilan bir xil ko'rinish) va tugmalar."""
    from apps.notifications import services as notify

    inquiry = (
        Inquiry.objects.select_related("customer", "region", "make", "model").filter(pk=inquiry_id).first()
    )
    if inquiry is None:
        return None
    title = _("Request") + f" · {inquiry.get_status_display()}"
    text = notify._inquiry_manager_text(inquiry, title)
    return text, notify.inquiry_manager_buttons(inquiry)


def manager_inquiry_lines(inquiries: list[Inquiry]) -> list[tuple[int, str]]:
    lines = []
    for inquiry in inquiries:
        first = inquiry.items.all()[:1]
        part = first[0].name if first else ""
        label = " · ".join(x for x in (inquiry.number, inquiry.vehicle_label, part) if x)
        lines.append((inquiry.pk, f"{label} — {inquiry.get_status_display()}"))
    return lines


def open_counts() -> dict:
    return {
        "new": Inquiry.objects.filter(status=Inquiry.Status.NEW).count(),
        "open": Inquiry.objects.filter(status__in=Inquiry.OPEN_STATUSES).count(),
        "awaiting_advance": Order.objects.filter(status=Order.Status.AWAITING_ADVANCE).count(),
    }
