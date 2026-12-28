"""So'rov yaratish (sayt, bot, menejer), variant qo'shish va mijozga yuborish."""

import datetime as dt

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.catalog.models import Part
from apps.core.utils import clean_part_number
from apps.core.models import BusinessSettings
from apps.customers.models import Customer
from apps.suppliers.models import CurrencyRate, PriceRule
from apps.suppliers.pricing import calculate_price, calculate_shipping

from .models import Inquiry, InquiryItem, Quote


def get_or_create_customer(
    phone: str = "",
    name: str = "",
    region=None,
    customer_type: str = "",
    workshop_name: str = "",
    language: str = "",
    telegram_id: int | None = None,
    telegram_username: str = "",
    instagram_username: str = "",
    consent: bool = False,
    trusted: bool = False,
) -> Customer:
    """Telefon (yoki Instagram) bo'yicha mijozni topadi yoki yaratadi.

    `trusted=False` (standart) — ma'lumot tasdiqlanmagan manbadan (saytdagi shakl, botda qo'lda yozilgan
    telefon): MAVJUD mijoz yozuviga umuman tegilmaydi (til, ism, rozilik va h.k. begona odam tomonidan
    o'zgartirilmasligi kerak), Telegram ID hech qachon bog'lanmaydi.

    `trusted=True` — telefon egasi tasdiqlangan (Telegram kontakti, SMS kod) yoki menejer kiritgan:
    mavjud mijozning bo'sh maydonlari to'ldiriladi, til yangilanadi. `telegram_id` faqat shu holda
    bog'lanadi (tasdiqlangan kontakt): bu ID boshqa mijozda bo'lsa, o'sha yerdan olib tashlanadi.
    """
    customer = None
    if phone:
        customer = Customer.objects.filter(phone=phone).first()
    if customer is None and trusted and telegram_id:
        bound = Customer.objects.filter(telegram_id=telegram_id).first()
        # Telefonsiz (eski) yozuvga tasdiqlangan telefon qo'shiladi; boshqa telefonli yozuv — boshqa mijoz
        if bound is not None and (not phone or not bound.phone):
            customer = bound
    if customer is None and instagram_username and not phone:
        customer = Customer.objects.filter(instagram_username__iexact=instagram_username).first()
    created = customer is None
    if created:
        customer = Customer(phone=phone or None)
    elif not trusted:
        return customer

    def fill(field, value):
        if value and not getattr(customer, field):
            setattr(customer, field, value)

    fill("phone", phone)
    fill("name", name)
    fill("region", region)
    fill("workshop_name", workshop_name)
    fill("telegram_username", telegram_username)
    fill("instagram_username", instagram_username)
    if customer_type and (created or customer_type == Customer.Type.WORKSHOP):
        customer.customer_type = customer_type
    if language:
        customer.language = language
    if consent and not customer.consent_at:
        customer.consent_at = timezone.now()
    if trusted and telegram_id:
        if customer.telegram_id != telegram_id:
            # Tasdiqlangan kontakt: eskirgan/begona bog'lanish almashtiriladi, ID boshqa mijozdan olinadi
            Customer.objects.filter(telegram_id=telegram_id).exclude(pk=customer.pk).update(
                telegram_id=None, telegram_verified_at=None
            )
            customer.telegram_id = telegram_id
            if telegram_username:
                customer.telegram_username = telegram_username
        customer.telegram_verified_at = timezone.now()
    customer.save()
    return customer


@transaction.atomic
def create_inquiry(customer: Customer, items: list[dict], channel: str, notify: bool = True, **fields) -> Inquiry:
    """`items` — [{"name", "part_number", "quantity", "note", "photo"}]. Kamida bitta qism nomi shart."""
    items = [i for i in items if (i.get("name") or "").strip()]
    if not items:
        raise ValidationError(_("Add at least one part."))
    inquiry = Inquiry(customer=customer, channel=channel, **fields)
    if not inquiry.region_id and customer.region_id:
        inquiry.region_id = customer.region_id
    inquiry.save()
    for data in items:
        InquiryItem.objects.create(
            inquiry=inquiry,
            name=data["name"].strip()[:255],
            part_number=(data.get("part_number") or "").strip()[:64],
            quantity=max(1, int(data.get("quantity") or 1)),
            note=(data.get("note") or "").strip()[:500],
            photo=data.get("photo") or "",
        )
    if notify:
        from apps.notifications import services as notify_service

        notify_service.inquiry_created(inquiry)
    return inquiry


# --- Variantlar --------------------------------------------------------------------


def default_markup(country: str = "", category_id=None):
    """(ustama foizi, minimal foyda) — narx qoidasidan yoki sozlamadan."""
    rule = PriceRule.match(country, category_id)
    if rule:
        return rule.markup_percent, rule.min_profit
    return BusinessSettings.get().default_markup_percent, 0


def stock_parts(numbers) -> dict:
    """So'ralgan raqamlardan omborda borlari: {tozalangan raqam: Part}."""
    clean = {clean_part_number(n) for n in numbers if n}
    clean.discard("")
    if not clean:
        return {}
    parts = Part.objects.filter(in_stock=True, number_clean__in=clean).select_related("brand").order_by("-pk")
    return {part.number_clean: part for part in parts}


PRICE_HISTORY_LIMIT = 5


def price_history(item: InquiryItem, number: str | None = None) -> list[Quote]:
    """Shu qismga oldin berilgan narxlar (yangisi birinchi): raqam bo'yicha; raqam yozilmagan bo'lsa —
    shu modeldagi avtomobilga xuddi shu nomdagi qism. Shu so'rovning o'z variantlari kirmaydi."""
    from apps.orders.models import Order, OrderItem

    clean = clean_part_number(item.part_number if number is None else number)
    history = Quote.objects.exclude(item__inquiry_id=item.inquiry_id)
    if clean:
        history = history.filter(number_clean=clean)
    elif item.inquiry.model_id and item.name.strip():
        history = history.filter(item__name__iexact=item.name.strip(), item__inquiry__model_id=item.inquiry.model_id)
    else:
        return []
    return list(
        history.select_related("supplier", "item__inquiry")
        .annotate(was_ordered=Exists(OrderItem.objects.filter(quote=OuterRef("pk")).exclude(order__status=Order.Status.CANCELLED)))
        .order_by("-created_at", "-pk")[:PRICE_HISTORY_LIMIT]
    )


def quote_defaults(in_stock: bool = False) -> dict:
    settings = BusinessSettings.get()
    return {
        "lead_time_min": settings.stock_lead_time_min_days if in_stock else settings.lead_time_min_days,
        "lead_time_max": settings.stock_lead_time_max_days if in_stock else settings.lead_time_max_days,
        "valid_until": timezone.localdate() + dt.timedelta(days=settings.quote_valid_days),
    }


def price_preview(
    cost, currency, markup_percent=None, supplier=None, customer=None, rate=None, *,
    shipping_cost=None, shipping_price=None, weight_kg=None, quantity: int = 1,
):
    """Menejerning narx shakli uchun: kursni topadi, qism narxini (1 dona) va olib kelish narxini
    (butun qator) alohida hisoblaydi. Saqlash ham aynan shu funksiyadan foydalanadi (preview = saqlangan narx)."""
    if rate is None:
        rate = CurrencyRate.latest(currency)
    if rate is None:
        return None, _("No rate entered for %(currency)s. Add today's rate first.") % {"currency": currency}
    min_profit = 0
    if markup_percent is None:
        markup_percent, min_profit = default_markup(supplier.country if supplier else "")
    discount = customer.discount_percent if customer and customer.discount_percent else 0
    calc = calculate_price(cost, rate, markup_percent, min_profit, discount)
    shipping = calculate_shipping(
        shipping_cost, shipping_price, weight_kg=weight_kg, country=supplier.country if supplier else "",
        quantity=quantity,
    )
    return {
        "rate": rate, "markup_percent": markup_percent, "discount_percent": discount, "calc": calc,
        "shipping": shipping,
    }, None


@transaction.atomic
def send_quotes(inquiry: Inquiry, user=None) -> Inquiry:
    """Variantlarni mijozga yuboradi: holat "narx yuborildi" va xabar.

    So'rov qatori qulflanadi va holat qulfdan keyin tekshiriladi: mijoz shu paytda variantni qabul qilgan
    bo'lsa (`create_order_from_quotes` ham shu qatorni qulflaydi), ACCEPTED holati ustidan yozilmaydi."""
    inquiry = Inquiry.objects.select_for_update().get(pk=inquiry.pk)
    quotes = Quote.objects.filter(item__inquiry=inquiry)
    if not quotes.exists():
        raise ValidationError(_("Add at least one price option first."))
    if inquiry.status in (Inquiry.Status.ACCEPTED,):
        raise ValidationError(_("The customer has already accepted the offer."))
    if not quotes.filter(valid_until__gte=timezone.localdate()).exists():
        raise ValidationError(_("All price options have expired. Update the “valid until” date first."))
    if user and not inquiry.manager_id:
        inquiry.manager = user
        inquiry.save(update_fields=["manager", "updated_at"])
    inquiry.set_status(Inquiry.Status.QUOTED)
    from apps.notifications import services as notify

    notify.inquiry_status_changed(inquiry)
    return inquiry


@transaction.atomic
def change_inquiry_status(inquiry: Inquiry, status: str, user=None, message: str = "", reason: str = "") -> Inquiry:
    """Menejer holatni o'zgartiradi. Mijozga xabar: aniqlik kerak, topilmadi.

    So'rov qatori qulflanadi, ACCEPTED tekshiruvi qulfdan keyin; faqat o'zgargan maydonlar saqlanadi."""
    allowed = {
        Inquiry.Status.NEW,
        Inquiry.Status.IN_REVIEW,
        Inquiry.Status.NEEDS_INFO,
        Inquiry.Status.NOT_FOUND,
        Inquiry.Status.REJECTED,
    }
    if status not in allowed:
        raise ValidationError(_("This status cannot be set manually."))
    inquiry = Inquiry.objects.select_for_update().get(pk=inquiry.pk)
    if inquiry.status == Inquiry.Status.ACCEPTED:
        raise ValidationError(_("The request has already become an order."))
    fields = ["status", "quoted_at", "closed_at", "updated_at"]
    if status == Inquiry.Status.NEEDS_INFO:
        inquiry.clarification_message = message
        fields.append("clarification_message")
    if status == Inquiry.Status.REJECTED:
        inquiry.reject_reason = reason or Inquiry.RejectReason.OTHER
        inquiry.reject_note = message[:255]
        fields += ["reject_reason", "reject_note"]
    if user and not inquiry.manager_id:
        inquiry.manager = user
        fields.append("manager")
    inquiry.set_status(status, save=False)
    inquiry.save(update_fields=fields)
    if status in (Inquiry.Status.NEEDS_INFO, Inquiry.Status.NOT_FOUND):
        from apps.notifications import services as notify

        notify.inquiry_status_changed(inquiry)
    return inquiry
