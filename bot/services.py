"""Botning barcha ORM mantig'i — oddiy sinxron funksiyalar.

Handlerlar bularni `asgiref.sync.sync_to_async` orqali chaqiradi; testlar esa to'g'ridan-to'g'ri
pytest-django bilan chaqiradi. Bu yerda aiogram import qilinmaydi.

Matnlar Django gettext orqali (msgid — inglizcha). Faol til handler middleware'ida
`translation.override(lang)` bilan o'rnatiladi.
"""

from __future__ import annotations

import io
import logging
import re
import uuid
from dataclasses import dataclass, field

from apps.core.models import BusinessSettings, Region
from apps.core.utils import is_standard_vin, is_valid_vin, normalize_phone, normalize_vin
from apps.customers.models import Customer, TelegramLoginToken
from apps.inquiries.models import Channel, Inquiry, Quote, ReplyTemplate
from apps.inquiries.parsing import match_vehicle  # noqa: F401 — bot/handlers/request.py ishlatadi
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
from django.db.models import Q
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


@dataclass
class LoginOutcome:
    result: str
    customer: Customer | None = None
    code: str = ""  # saytda kiritiladigan bir martalik kod (faqat OK bo'lsa)

    def __iter__(self):  # `result, customer = confirm_login(...)` ko'rinishida ham ishlatish mumkin
        return iter((self.result, self.customer))


def check_login_token(token: str) -> str:
    """Kontakt so'rashdan oldin tokenni tekshirish. Tasdiqlangan token qayta tasdiqlanmaydi."""
    obj = TelegramLoginToken.objects.filter(token=token).first()
    if obj is None:
        return LoginResult.NOT_FOUND
    if obj.used_at or obj.confirmed_at:
        return LoginResult.USED
    if obj.is_expired:
        return LoginResult.EXPIRED
    return LoginResult.OK


def _contact_phone(phone) -> str:
    return normalize_phone("+" + str(phone or "").lstrip("+"))


def bind_verified_contact(telegram_id: int, phone: str, name: str = "", username: str = "", language: str = "",
                          consent: bool = False) -> Customer:
    """Telegram tasdiqlagan kontakt (contact.user_id == yuboruvchi): shu telefonli mijoz yozuviga Telegram
    akkaunti bog'lanadi. Eskirgan/begona bog'lanish almashtiriladi, bu ID boshqa mijozdan olib tashlanadi —
    raqamning haqiqiy egasi har doim o'z hisobini tiklay oladi."""
    return get_or_create_customer(
        phone=phone, name=(name or "")[:150], telegram_id=telegram_id, telegram_username=username or "",
        language=language, consent=consent, trusted=True,
    )


@transaction.atomic
def confirm_login(
    token: str,
    telegram_id: int,
    contact_user_id: int | None,
    phone: str,
    name: str = "",
    username: str = "",
    language: str = "",
) -> LoginOutcome:
    """Mijoz botda o'z kontaktini ulashdi → token tasdiqlanadi va bir martalik kod beriladi.

    Sayt sahifasi mijozni faqat shu kod kiritilgach kiritadi (fishingdan himoya: begona brauzerdagi
    havolani bosgan odamning kodi uning o'zida qoladi). Boshqa odamning (forward qilingan) kontakti
    qabul qilinmaydi; tasdiqlangan token ikkinchi marta (boshqa akkaunt bilan ham) tasdiqlanmaydi.
    """
    if not contact_user_id or contact_user_id != telegram_id:
        return LoginOutcome(LoginResult.MISMATCH)
    obj = TelegramLoginToken.objects.select_for_update().filter(token=token).first()
    if obj is None:
        return LoginOutcome(LoginResult.NOT_FOUND)
    if obj.used_at or obj.confirmed_at:
        return LoginOutcome(LoginResult.USED)
    if obj.is_expired:
        return LoginOutcome(LoginResult.EXPIRED)
    phone = _contact_phone(phone)
    if not phone:
        return LoginOutcome(LoginResult.BAD_PHONE)
    # Kontakt ulashishdan oldin rozilik matni ko'rsatiladi (bot xabarida) — rozilik qayd etiladi
    customer = bind_verified_contact(telegram_id, phone, name, username, language, consent=True)
    obj.customer = customer
    obj.confirmed_at = timezone.now()
    code = obj.set_code()
    obj.save(update_fields=["customer", "confirmed_at", "code_hash", "code_attempts"])
    return LoginOutcome(LoginResult.OK, customer, code)


def save_verified_contact(telegram_id: int, contact_user_id: int | None, phone: str, name: str = "",
                          username: str = "", language: str = "") -> Customer | None:
    """Menyu tashqarisida ulashilgan o'z kontakti: mijoz yozuviga bog'laymiz."""
    if not contact_user_id or contact_user_id != telegram_id:
        return None
    phone = _contact_phone(phone)
    if not phone:
        return None
    return bind_verified_contact(telegram_id, phone, name, username, language)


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
        if order.shipping_total:
            # Tovar va chet eldan olib kelish alohida summalar
            extra.append(
                _("Goods: %(goods)s so'm, shipping from abroad: %(shipping)s so'm")
                % {"goods": format_amount(order.goods_total), "shipping": format_amount(order.shipping_total)}
            )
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


def subscribe_by_token(kind: str, token: str, chat_id: int, language: str = "") -> tuple[RecordInfo | None, bool]:
    """`inq_<token>` / `ord_<token>` havolasi: yozuv holati va shu chatni SHU yozuv xabarlariga obuna qilish.

    Telegram akkaunti mijoz yozuviga BOG'LANMAYDI (havola tasdiq emas — uni boshqa odam ham olishi mumkin):
    chat faqat shu so'rov/buyurtma xabarlarini oladi. (yozuv ma'lumoti, obuna bo'ldimi)
    """
    model = Inquiry if kind == "inquiry" else Order
    obj = model.objects.select_related("customer").filter(token=token).first()
    if obj is None:
        return None, False
    if obj.customer.telegram_id == chat_id:
        subscribed = True
    elif obj.notify_chat_id in (None, chat_id):
        if obj.notify_chat_id is None:
            model.objects.filter(pk=obj.pk, notify_chat_id__isnull=True).update(notify_chat_id=chat_id)
        subscribed = model.objects.filter(pk=obj.pk, notify_chat_id=chat_id).exists()
    else:
        # Boshqa chat allaqachon obuna — uni almashtirmaymiz
        subscribed = False
    lang = language or obj.customer.language
    info = _inquiry_info(obj, lang) if kind == "inquiry" else _order_info(obj, lang)
    return info, subscribed


def _visible_filter(telegram_id: int, customer: Customer | None) -> Q:
    """Shu Telegram chat ko'ra oladigan yozuvlar: tasdiqlangan mijoz yozuvlari + obuna bo'lingan yozuvlar."""
    condition = Q(notify_chat_id=telegram_id)
    if customer is not None:
        condition |= Q(customer=customer)
    return condition


# --- Mening buyurtmalarim -------------------------------------------------------------------


def list_customer_records(telegram_id: int, language: str = "", limit: int = 10) -> dict:
    """Ochiq so'rovlar va yakunlanmagan buyurtmalar: shu Telegram akkauntiga (tasdiqlangan kontakt orqali)
    bog'langan mijozniki va shu chat obuna bo'lgan yozuvlar. Boshqa hech narsa ko'rsatilmaydi."""
    customer = get_customer(telegram_id)
    lang = language or (customer.language if customer else "")
    visible = _visible_filter(telegram_id, customer)
    inquiries = (
        Inquiry.objects.filter(visible, status__in=Inquiry.OPEN_STATUSES)
        .select_related("make", "model")
        .prefetch_related("items")
        .order_by("-created_at")[:limit]
    )
    orders = Order.objects.filter(visible).exclude(status__in=ORDER_FINAL_STATUSES).order_by("-created_at")[:limit]
    known = customer is not None or Inquiry.objects.filter(notify_chat_id=telegram_id).exists()
    return {
        "customer": customer,
        "known": known,
        "inquiries": [_inquiry_info(i, lang) for i in inquiries],
        "orders": [_order_info(o, lang) for o in orders],
    }


def find_own_record(telegram_id: int, text: str, language: str = "") -> RecordInfo | None:
    """Yozilgan raqam bo'yicha holat — faqat shu chat ko'ra oladigan yozuv bo'lsa."""
    number = parse_number(text)
    if not number:
        return None
    customer = get_customer(telegram_id)
    lang = language or (customer.language if customer else "")
    visible = _visible_filter(telegram_id, customer)
    if number.startswith("Z-"):
        inquiry = Inquiry.objects.filter(visible, number=number).first()
        return _inquiry_info(inquiry, lang) if inquiry else None
    order = Order.objects.filter(visible, number=number).first()
    return _order_info(order, lang) if order else None


# --- So'rov yaratish -----------------------------------------------------------------------


def validate_vin(text: str) -> str:
    """To'g'ri VIN/kuzov raqami bo'lsa — normallashtirilgan qiymat, aks holda bo'sh satr."""
    vin = normalize_vin(text)
    return vin if is_valid_vin(vin) else ""


def active_regions(language: str = "") -> list[tuple[int, str]]:
    with translation.override(language or settings.LANGUAGE_CODE):
        return [(r.pk, r.name) for r in Region.objects.filter(is_active=True).order_by("sort_order", "name")]


def is_active_region(region_id) -> bool:
    try:
        return Region.objects.filter(pk=int(region_id), is_active=True).exists()
    except (TypeError, ValueError):
        return False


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

    Xavfsizlik: Telegram akkaunti mijoz yozuviga FAQAT tasdiqlangan kontakt (Telegram o'zi tasdiqlagan
    telefon) orqali bog'lanadi. Qo'lda yozilgan telefon hech qachon Telegramni bog'lamaydi va mavjud mijoz
    yozuvini o'zgartirmaydi (til, ism, rozilik) — so'rov shu telefon egasining yozuviga tushadi, bu chat esa
    faqat shu so'rov xabarlarini oladi (`Inquiry.notify_chat_id`).
    """
    customer = get_customer(telegram_id)
    if customer is not None:
        # Bu akkaunt ilgari tasdiqlangan kontakt bilan bog'langan — o'z yozuvi
        changed = []
        if (phone_verified and phone and not customer.phone
                and not Customer.objects.filter(phone=phone).exists()):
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
    if phone_verified:
        customer = bind_verified_contact(telegram_id, phone, name, username, language, consent=True)
        if region and not customer.region_id:
            customer.region = region
            customer.save(update_fields=["region"])
        return customer
    # Tasdiqlanmagan telefon: mavjud mijozga tegilmaydi, yangi mijoz Telegramsiz yaratiladi
    return get_or_create_customer(phone=phone, name=name[:150], region=region, language=language, consent=True)


# Bot qabul qiladigan rasm formatlari (Pillow nomi → kengaytma)
PHOTO_FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}


def _photo(content: bytes | None, prefix: str) -> ContentFile | None:
    """Rasmni Pillow bilan tekshiradi va haqiqiy formatiga mos kengaytma bilan qaytaradi.
    Rasm bo'lmagan, juda katta yoki qo'llab-quvvatlanmaydigan (masalan, HEIC) fayl — None."""
    if not content:
        return None
    if len(content) > settings.UPLOAD_MAX_IMAGE_MB * 1024 * 1024:
        return None
    try:
        from PIL import Image

        with Image.open(io.BytesIO(content)) as image:
            fmt = image.format
            image.verify()
    except Exception:  # noqa: BLE001 — buzuq yoki rasm bo'lmagan fayl
        logger.info("Botdagi fayl rasm sifatida qabul qilinmadi")
        return None
    ext = PHOTO_FORMATS.get(fmt or "")
    if not ext:
        return None
    return ContentFile(content, name=f"{prefix}-{uuid.uuid4().hex[:8]}.{ext}")


class DuplicateSubmission(Exception):
    """Shu so'rov allaqachon yuborilgan (tasdiqlash tugmasi ikki marta bosildi)."""


SUBMIT_KEY = "bot:submit:{}"


def create_bot_inquiry(telegram_id: int, username: str, language: str, data: dict,
                       files: dict | None = None, notify: bool = True) -> Inquiry:
    """FSM'da yig'ilgan ma'lumotdan so'rov yaratadi.

    `data`: vin, vehicle_text, make_id, model_id, year, reg_photo (file_id), items [{name, quantity, photo}],
    phone, name, phone_verified, region_id, comment, submit_key (takroriy yuborishdan himoya).
    `files`: {file_id: bytes} — handler Telegram'dan yuklab olgan rasmlar.
    Natijada `inquiry.skipped_photos` — qabul qilinmagan rasmlar soni.
    """
    files = files or {}
    phone = normalize_phone(data.get("phone") or "")
    if not phone:
        raise ValidationError(_("Enter a valid phone number."))
    region = Region.objects.filter(pk=data.get("region_id"), is_active=True).first() if data.get("region_id") else None
    if region is None:
        # Viloyat majburiy (docs/03): eskirgan yoki noto'g'ri tugma
        raise ValidationError(_("Choose the region with the buttons:"), code="region")
    skipped = 0
    items = []
    for item in data.get("items") or []:
        name = (item.get("name") or "").strip()
        if not name:
            continue
        photo = None
        if item.get("photo"):
            photo = _photo(files.get(item["photo"]), "part")
            skipped += photo is None
        items.append({"name": name, "quantity": item.get("quantity") or 1, "photo": photo})
    if not items:
        raise ValidationError(_("Add at least one part."))
    submit_key = data.get("submit_key") or ""
    if submit_key and not cache.add(SUBMIT_KEY.format(submit_key), 1, 60 * 60 * 24):
        raise DuplicateSubmission()
    try:
        with transaction.atomic():
            inquiry = _create_bot_inquiry(telegram_id, username, language, data, files, phone, region, items, skipped)
    except Exception:
        if submit_key:
            cache.delete(SUBMIT_KEY.format(submit_key))
        raise
    if notify:
        # Mijozga "so'rov qabul qilindi" xabarini bot o'zi darhol yuboradi (takror bo'lmasligi uchun
        # apps.notifications ning mijoz xabari ishlatilmaydi) — menejerlarga xabar alohida yuboriladi.
        transaction.on_commit(lambda: _notify_managers_new(inquiry.pk))
    return inquiry


def _create_bot_inquiry(telegram_id, username, language, data, files, phone, region, items, skipped) -> Inquiry:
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
        "region": region,
        # Shu chat so'rov holatini oladi (mijoz yozuviga Telegram bog'lanmagan bo'lsa ham)
        "notify_chat_id": telegram_id,
    }
    notes = []
    if customer.phone != phone:
        # Mijoz yozuvidagi raqamdan farqli raqam yozilgan — menejer ko'rishi uchun izohga qo'shamiz
        notes.append(_("Contact phone for this request: %(phone)s") % {"phone": phone})
    if data.get("make_id"):
        make = Make.objects.filter(pk=data["make_id"]).first()
        if make:
            fields["make"] = make
            if data.get("model_id"):
                model = make.models.filter(pk=data["model_id"]).first()
                if model:
                    fields["model"] = model
                    fields["vehicle_type"] = model.vehicle_type
    if data.get("reg_photo"):
        reg = _photo(files.get(data["reg_photo"]), "registration")
        if reg:
            fields["registration_photo"] = reg
        else:
            skipped += 1
    if skipped:
        notes.append(_("Photos not received from Telegram: %(count)s") % {"count": skipped})
    if notes:
        fields["customer_comment"] = "\n".join(x for x in (*notes, fields["customer_comment"]) if x)
    inquiry = create_inquiry(customer, items, channel=Channel.TELEGRAM, notify=False, **fields)
    inquiry.skipped_photos = skipped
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


def _awaiting_answer(telegram_id: int) -> Inquiry | None:
    """Mijozdan aniqlik so'ralgan yagona so'rov. Bir nechta bo'lsa — None: qaysi biriga javobligi noma'lum."""
    found = list(
        Inquiry.objects.filter(
            _visible_filter(telegram_id, get_customer(telegram_id)), status=Inquiry.Status.NEEDS_INFO
        )[:2]
    )
    return found[0] if len(found) == 1 else None


def append_customer_reply(telegram_id: int, replied_text: str, text: str, photo_id: str = "") -> Inquiry | None:
    """Mijoz "aniqlik kerak" xabariga javob berdi → so'rov izohiga qo'shamiz va menejerlarga xabar beramiz.

    `replied_text` — javob berilgan bot xabari (raqami shundan olinadi). Bo'sh bo'lsa (mijoz "javob berish"
    ni bosmay yozgan) — aniqlik so'ralgan yagona so'rovga qo'shiladi.
    `photo_id` — mijoz yuborgan rasmning Telegram file_id si: rasm menejerlarga Telegram'da uzatiladi, serverda
    saqlanmaydi (shaxsiy ma'lumot minimal)."""
    text = (text or "").strip()
    if not text and not photo_id:
        return None
    if replied_text:
        number = parse_number(replied_text)
        if not number or not number.startswith("Z-"):
            return None
        customer = get_customer(telegram_id)
        inquiry = Inquiry.objects.filter(_visible_filter(telegram_id, customer), number=number).first()
    else:
        inquiry = _awaiting_answer(telegram_id)
    if inquiry is None or not inquiry.is_open:
        return None
    fields = ["customer_comment", "updated_at"]
    vin = validate_vin(text)
    if vin and is_standard_vin(vin) and not inquiry.vin:
        inquiry.vin = vin
        fields.append("vin")
    if photo_id:
        with translation.override(settings.LANGUAGE_CODE):
            text = " ".join(x for x in (_("[photo sent in Telegram]"), text) if x)
    stamp = timezone.localtime().strftime("%d.%m.%Y %H:%M")
    entry = f"[{stamp}] {text[:2000]}"
    inquiry.customer_comment = f"{inquiry.customer_comment}\n{entry}".strip() if inquiry.customer_comment else entry
    inquiry.save(update_fields=fields)
    from apps.notifications import services as notify
    from apps.notifications.tasks import send_telegram_photo

    def send():
        try:
            with translation.override(settings.LANGUAGE_CODE):
                message = "\n".join(
                    [
                        "<b>" + notify._esc(_("💬 Customer reply: %(number)s") % {"number": inquiry.number}) + "</b>",
                        notify._esc(text[:2000]),
                    ]
                )
                if photo_id:
                    for chat_id in notify.manager_chat_ids():
                        send_telegram_photo.delay(chat_id, photo_id, _("Photo for request %(number)s") % {
                            "number": inquiry.number})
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
# Mijozga yuboriladigan aniqlashtirish matni chegarasi (Telegram xabariga sig'ishi uchun)
MAX_CLARIFICATION = 1000


@dataclass
class ActionResult:
    ok: bool
    message: str
    inquiry: Inquiry | None = None
    # Mijozga xabar qaysi kanal orqali ketadi: "telegram", "sms" yoki None (xabar yuborilmaydi)
    channel: str | None = None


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
            if action == "needs_info" and len(message.strip()) > MAX_CLARIFICATION:
                return ActionResult(
                    False, _("The text is too long: maximum %(n)s characters.") % {"n": MAX_CLARIFICATION}, inquiry
                )
            change_inquiry_status(inquiry, action, user=user, message=message.strip())
    except ValidationError as exc:
        return ActionResult(False, " ".join(str(m) for m in exc.messages), inquiry)
    inquiry.refresh_from_db()
    from apps.notifications import services as notify

    return ActionResult(
        True,
        _("%(number)s: %(status)s") % {"number": inquiry.number, "status": inquiry.get_status_display()},
        inquiry,
        channel=notify.customer_channel(inquiry.customer, inquiry.notify_chat_id),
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


def reply_templates() -> list[tuple[int, str]]:
    """Tayyor savollar tugmalari: [(id, tugma matni)] — xodim tilida."""
    return [(t.pk, t.title) for t in ReplyTemplate.objects.filter(is_active=True)[:12]]


def send_reply_template(telegram_id: int, inquiry_id: int, template_id: int) -> ActionResult:
    """Tayyor savolni mijozga uning tilida yuboradi (holat — "aniqlik kerak")."""
    template = ReplyTemplate.objects.filter(pk=template_id, is_active=True).first()
    inquiry = Inquiry.objects.select_related("customer").filter(pk=inquiry_id).first()
    if template is None or inquiry is None:
        return ActionResult(False, _("Request not found.") if inquiry is None else _("This question was removed."))
    text = template.text_for(inquiry.customer.language or inquiry.language)
    return manager_action(telegram_id, inquiry_id, "needs_info", text)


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
        "to_confirm": Order.objects.filter(status=Order.Status.AWAITING_CONFIRMATION).count(),
        "awaiting_advance": Order.objects.filter(status=Order.Status.AWAITING_ADVANCE).count(),
    }
