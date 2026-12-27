"""Buyurtma biznes qoidalari: oldindan to'lov, holatlar, bekor qilish, qaytarish, katalogni boyitish.

Barcha foiz va chegaralar `BusinessSettings` dan olinadi (kodda qattiq yozilmaydi).
"""

from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.catalog.models import Brand, Part, PartFitment
from apps.catalog.services import link_analogs
from apps.core.models import BusinessSettings
from apps.core.services import lead_time_range, return_deadline
from apps.core.utils import clean_part_number, format_amount, percent_of
from apps.inquiries.models import Inquiry, Quote

from .models import Order, OrderCancellation, OrderItem, OrderStatusLog, Payment, ReturnRequest

# --- Oldindan to'lov ---------------------------------------------------------------


def advance_rules(settings: BusinessSettings | None = None) -> dict:
    """Oldindan to'lov qoidalarining surati (buyurtma yaratilganda `Order.advance_rules` ga yoziladi).

    Mijoz buyurtma paytida ko'rgan shartlar keyin sozlama o'zgarsa ham o'zgarmasligi uchun saqlanadi."""
    settings = settings or BusinessSettings.get()
    return {
        "threshold": int(settings.advance_threshold),
        "percent_low": int(settings.advance_percent_low),
        "percent_high": int(settings.advance_percent_high),
        "threshold_includes_delivery": bool(settings.threshold_includes_delivery),
        "advance_includes_shipping": bool(settings.advance_includes_shipping),
    }


def advance_terms_from_rules(rules: dict, goods_total: int, shipping_total: int = 0, delivery_fee: int = 0):
    """(foiz, summa) — berilgan qoidalar surati bo'yicha (`advance_rules`)."""
    shipping_total = int(shipping_total or 0)
    delivery_fee = int(delivery_fee or 0)
    threshold_base = goods_total + (shipping_total + delivery_fee if rules["threshold_includes_delivery"] else 0)
    percent = rules["percent_low"] if threshold_base <= rules["threshold"] else rules["percent_high"]
    base = goods_total + (shipping_total if rules["advance_includes_shipping"] else 0)
    return percent, percent_of(base, percent)


def advance_terms(
    goods_total: int, shipping_total: int = 0, delivery_fee: int = 0, settings: BusinessSettings | None = None,
):
    """(foiz, summa) — oldindan to'lov (joriy sozlamalar bo'yicha).

    Biznes egasi qarori (2026-12-16): chegara (50 mln) va foiz (30% / 50%) **faqat tovar summasidan**;
    chet eldan olib kelish va viloyatga yetkazish alohida, qolgan to'lov bilan to'lanadi. Sozlamalar:
    - `threshold_includes_delivery` — chegarani tekshirishda olib kelish + viloyatga yetkazish ham qo'shiladi;
    - `advance_includes_shipping` — foiz tovar + chet eldan olib kelish summasidan olinadi.
    Chegara ham past foizga kiradi (summa ≤ chegara → past foiz).
    """
    return advance_terms_from_rules(advance_rules(settings), goods_total, shipping_total, delivery_fee)


def advance_is_open(order: Order) -> bool:
    """Oldindan to'lov shartlarini hali o'zgartirish mumkinmi: buyurtma menejer tasdig'ini yoki oldindan to'lovni kutmoqda,
    tasdiqlangan mijoz to'lovi ham, tasdiq kutayotgan "To'ladim" xabari ham yo'q."""
    from .models import PaymentClaim

    return (
        order.pk is not None
        and order.status in (Order.Status.AWAITING_CONFIRMATION, Order.Status.AWAITING_ADVANCE)
        and order.amount_paid == 0
        and not PaymentClaim.objects.filter(order_id=order.pk, status=PaymentClaim.Status.PENDING).exists()
    )


def recalculate_totals(order: Order, save=True, recompute_advance: bool = False):
    """jami = tovar summasi + chet eldan olib kelish + viloyatga yetkazish.

    Oldindan to'lov (foiz va summa) buyurtma yaratilganda belgilanadi va keyin **o'zgarmaydi** (docs/03 §3.6):
    mijoz aniq summaga rozi bo'lgan, egasi sozlamani keyin o'zgartirsa ham eski buyurtma shartlari qoladi.
    `recompute_advance=True` — faqat hali hech narsa to'lanmagan bo'lsa (`advance_is_open`) va buyurtmada
    saqlangan qoidalar surati (`Order.advance_rules`) bo'yicha qayta hisoblanadi; surat yo'q (eski buyurtma)
    bo'lsa — o'zgartirilmaydi."""
    items = list(order.items.all())
    order.goods_total = sum(item.line_total for item in items)
    order.shipping_total = sum(item.shipping_price or 0 for item in items)
    order.total = order.goods_total + order.shipping_total + (order.delivery_fee or 0)
    fields = ["goods_total", "shipping_total", "total", "updated_at"]
    if recompute_advance and order.advance_rules and advance_is_open(order):
        order.advance_percent, order.advance_amount = advance_terms_from_rules(
            order.advance_rules, order.goods_total, order.shipping_total, order.delivery_fee
        )
        fields += ["advance_percent", "advance_amount"]
    if save:
        order.save(update_fields=fields)
    return order


@transaction.atomic
def set_delivery_fee(order: Order, fee: int) -> tuple[Order, bool]:
    """Viloyatga yetkazish narxini kiritadi (docs/03 §3.6): jami va qolgan qarz qayta hisoblanadi,
    oldindan to'lov o'zgarmaydi. Faqat faol (yakunlanmagan / bekor qilinmagan) buyurtmada.

    Istisno: buyurtma qoidalarida "chegarani tekshirishda yetkazish ham qo'shiladi" yoqilgan bo'lsa va hali
    hech narsa to'lanmagan bo'lsa — oldindan to'lov shu qoidalar bo'yicha qayta hisoblanadi.
    Qaytaradi: (buyurtma, oldindan to'lov o'zgardimi)."""
    fee = int(fee or 0)
    if fee < 0:
        raise ValidationError(_("The amount cannot be negative."))
    order = Order.objects.select_for_update().get(pk=order.pk)
    if not order.is_active:
        raise ValidationError(_("The delivery fee cannot be changed for a closed order."))
    new_total = order.goods_total + order.shipping_total + fee
    paid = order.amount_paid
    if new_total < paid:
        raise ValidationError(
            _("The total cannot be less than the amount already paid (%(paid)s so'm).")
            % {"paid": format_amount(paid)}
        )
    before = (order.advance_percent, order.advance_amount)
    order.delivery_fee = fee
    order.save(update_fields=["delivery_fee", "updated_at"])
    recompute = bool(order.advance_rules.get("threshold_includes_delivery")) if order.advance_rules else False
    recalculate_totals(order, recompute_advance=recompute)
    return order, (order.advance_percent, order.advance_amount) != before


def advance_base(order: Order) -> int:
    """Foiz olinadigan summa: tovar (buyurtma qoidasida yoqilgan bo'lsa + chet eldan olib kelish)."""
    rules = order.advance_rules or advance_rules()
    return order.goods_total + (order.shipping_total if rules.get("advance_includes_shipping") else 0)


def _apply_advance_percent(order: Order, percent: int) -> None:
    """Menejer tanlagan foiz: summa buyurtma qoidalaridagi asosdan (tovar yoki tovar + olib kelish) olinadi.

    Foiz qoidalar suratiga ham yoziladi — yetkazish narxi keyin o'zgarsa, qayta hisoblash uni bekor qilmasin."""
    percent = int(percent)
    if not 1 <= percent <= 100:
        raise ValidationError(_("The advance percentage must be from 1 to 100."))
    rules = {**advance_rules(), **(order.advance_rules or {}), "percent_low": percent, "percent_high": percent}
    order.advance_rules = rules
    order.advance_percent, order.advance_amount = advance_terms_from_rules(
        rules, order.goods_total, order.shipping_total, order.delivery_fee
    )
    order.save(update_fields=["advance_rules", "advance_percent", "advance_amount", "updated_at"])


@transaction.atomic
def confirm_order(order: Order, user=None, percent: int | None = None, note: str = "") -> Order:
    """Menejer mijoz yuborgan buyurtmani tasdiqlaydi va kerak bo'lsa oldindan to'lov foizini o'zgartiradi
    (masalan 50% yoki 100%). Shundan keyingina mijozda to'lov bo'limi ochiladi."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status != Order.Status.AWAITING_CONFIRMATION:
        raise ValidationError(_("The order has already been confirmed."))
    if percent is not None and percent != order.advance_percent:
        _apply_advance_percent(order, percent)
    _apply_status(order, Order.Status.AWAITING_ADVANCE, user, note, False)
    from apps.notifications import services as notify

    notify.order_confirmed(order)
    return order


@transaction.atomic
def set_advance_percent(order: Order, percent: int) -> tuple[Order, bool]:
    """Tasdiqlangan, lekin hali hech narsa to'lanmagan buyurtmada foizni tuzatadi; mijozga yangi summa yuboriladi.
    Qaytaradi: (buyurtma, o'zgardimi)."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status != Order.Status.AWAITING_ADVANCE or not advance_is_open(order):
        raise ValidationError(_("The advance percentage can be changed only before the customer pays."))
    if int(percent) == order.advance_percent:
        return order, False
    _apply_advance_percent(order, percent)
    from apps.notifications import services as notify

    notify.advance_changed(order)
    return order, True


def check_requested_advance(amount: int, minimum: int, total: int) -> int:
    """Mijoz tanlagan oldindan to'lov: eng kam summadan kam ham, buyurtma jamidan ko'p ham bo'lmasin.
    Eng kam summaga teng bo'lsa 0 saqlanadi ("alohida tanlanmagan")."""
    if amount < minimum:
        raise ValidationError(
            _("The amount cannot be less than the minimum advance payment (%(min)s so'm).")
            % {"min": format_amount(minimum)}
        )
    if amount > total:
        raise ValidationError(
            _("The amount cannot be more than the order total (%(total)s so'm).") % {"total": format_amount(total)}
        )
    return 0 if amount == minimum else amount


@transaction.atomic
def set_requested_advance(order: Order, amount: int) -> Order:
    """Mijoz to'lov sahifasida "Boshqa summa" ni tanlaydi. Buyurtmaning boshqa shartlari o'zgarmaydi."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status != Order.Status.AWAITING_ADVANCE or not advance_is_open(order):
        raise ValidationError(_("The amount can no longer be changed."))
    order.advance_requested = check_requested_advance(amount, order.advance_amount, order.total)
    order.save(update_fields=["advance_requested", "updated_at"])
    return order


def selection_totals(quotes, settings: BusinessSettings | None = None) -> dict:
    """Mijoz tanlagan variantlar bo'yicha summalar (variant tanlash sahifasi, menejer preview'i uchun).

    Buyurtma yaratilganda `recalculate_totals` aynan shu qoidalar bilan hisoblaydi (viloyatga yetkazish
    hali noma'lum — 0)."""
    goods = sum(quote.line_total for quote in quotes)
    shipping = sum(quote.shipping_price or 0 for quote in quotes)
    percent, advance = advance_terms(goods, shipping, 0, settings)
    return {
        "goods": goods,
        "shipping": shipping,
        "total": goods + shipping,
        "advance_percent": percent,
        "advance": advance,
    }


# --- Buyurtma yaratish -------------------------------------------------------------


@transaction.atomic
def create_order_from_quotes(
    inquiry: Inquiry,
    quotes: list[Quote],
    delivery_method: str = Order.DeliveryMethod.TAXI,
    region=None,
    city: str = "",
    address: str = "",
    comment: str = "",
    advance: int | None = None,
) -> Order:
    """Mijoz variantlarni tanlaganda buyurtma yaratadi. Har bir so'ralgan qism uchun ko'pi bilan bitta variant.

    Buyurtma "menejer tasdig'i kutilmoqda" holatida ochiladi: to'lov `confirm_order` dan keyin so'raladi.
    `advance` — mijoz eng kam summadan ko'proq to'lamoqchi bo'lsa tanlagan summasi."""
    inquiry = Inquiry.objects.select_for_update().get(pk=inquiry.pk)
    if inquiry.status != Inquiry.Status.QUOTED:
        raise ValidationError(_("This request can no longer be accepted."))
    if not quotes:
        raise ValidationError(_("Choose at least one option."))
    seen_items = set()
    for quote in quotes:
        if quote.item.inquiry_id != inquiry.pk:
            raise ValidationError(_("Invalid option."))
        if quote.item_id in seen_items:
            raise ValidationError(_("Only one option can be chosen for each part."))
        if quote.is_expired:
            raise ValidationError(
                _("The price for “%(name)s” has expired. Please contact the manager.") % {"name": quote.item.name}
            )
        seen_items.add(quote.item_id)

    order = Order.objects.create(
        customer=inquiry.customer,
        # Oldindan to'lov qoidalari shu paytdagi sozlamalardan olinadi va buyurtmada qotib qoladi
        advance_rules=advance_rules(),
        inquiry=inquiry,
        status=Order.Status.AWAITING_CONFIRMATION,
        delivery_method=delivery_method,
        region=region or inquiry.region or inquiry.customer.region,
        # Shahar/manzil faqat aniq berilganda yoziladi: mijoz profilidagi manzil boshqa odamga
        # (so'rovni begona telefon bilan yuborgan) buyurtma orqali o'tib ketmasin
        city=city,
        address=address,
        customer_comment=comment,
    )
    for quote in quotes:
        OrderItem.objects.create(
            order=order,
            quote=quote,
            part=quote.part,
            name=quote.item.name,
            kind=quote.kind,
            brand_name=quote.brand_name,
            part_number=quote.part_number,
            quantity=quote.item.quantity,
            price=quote.sale_price,
            cost_uzs=quote.goods_cost_total // max(quote.item.quantity, 1),
            shipping_method=quote.shipping_method,
            shipping_note=quote.shipping_note,
            shipping_price=quote.shipping_price or 0,
            shipping_cost=quote.shipping_cost or 0,
        )
    recalculate_totals(order, recompute_advance=True)
    if advance is not None:
        order.advance_requested = check_requested_advance(advance, order.advance_amount, order.total)
        order.save(update_fields=["advance_requested"])
    OrderStatusLog.objects.create(order=order, status=order.status)
    inquiry.set_status(Inquiry.Status.ACCEPTED)

    from apps.notifications import services as notify

    notify.order_created(order)
    return order


# --- Holatlar ----------------------------------------------------------------------


@transaction.atomic
def change_status(order: Order, new_status: str, user=None, note: str = "", notify_customer: bool = True) -> Order:
    order = Order.objects.select_for_update().get(pk=order.pk)
    if new_status not in order.TRANSITIONS.get(order.status, []):
        raise ValidationError(
            _("Status cannot be changed from “%(old)s” to “%(new)s”.")
            % {"old": order.get_status_display(), "new": Order.Status(new_status).label}
        )
    if order.status == Order.Status.AWAITING_CONFIRMATION:
        raise ValidationError(_("Use “Confirm the order” to set this status."))
    if new_status == Order.Status.ADVANCE_RECEIVED:
        raise ValidationError(_("Use “Confirm advance payment” to set this status."))
    if new_status == Order.Status.COMPLETED:
        ensure_no_pending_claims(order)
    if new_status == Order.Status.COMPLETED and order.balance_due > 0:
        raise ValidationError(
            _("The order is not fully paid. Remaining: %(amount)s so'm.")
            % {"amount": format_amount(order.balance_due)}
        )
    _apply_status(order, new_status, user, note, notify_customer)
    return order


def pending_claims_count(order: Order) -> int:
    from .models import PaymentClaim

    return PaymentClaim.objects.filter(order_id=order.pk, status=PaymentClaim.Status.PENDING).count()


def ensure_no_pending_claims(order: Order) -> None:
    """Tasdiq kutayotgan "To'ladim" xabari bo'lsa buyurtma yopilmaydi (bekor qilish / yakunlash):
    aks holda mijoz yuborgan pul hisob-kitobga kirmay qoladi va yopiq buyurtmada uni tasdiqlab bo'lmaydi."""
    if pending_claims_count(order):
        raise ValidationError(
            _("The customer has reported a payment that is waiting for confirmation. "
              "Confirm or reject pending payments first."),
            code="pending_claims",
        )


def _apply_status(order: Order, new_status: str, user, note: str, notify_customer: bool):
    order.status = new_status
    fields = ["status", "updated_at"]
    if new_status == Order.Status.COMPLETED:
        order.handed_over_at = order.handed_over_at or timezone.localdate()
        order.closed_at = timezone.now()
        fields += ["handed_over_at", "closed_at"]
    if new_status in (Order.Status.CANCELLED, Order.Status.RETURNED):
        order.closed_at = timezone.now()
        fields.append("closed_at")
    order.save(update_fields=fields)
    OrderStatusLog.objects.create(order=order, status=new_status, changed_by=user, note=note)
    if notify_customer and new_status not in Order.SILENT_STATUSES:
        from apps.notifications import services as notify

        notify.order_status_changed(order)


CUSTOMER_PAYMENT_KINDS = (Payment.Kind.ADVANCE, Payment.Kind.REMAINING)


@transaction.atomic
def record_payment(
    order: Order, kind: str, amount: int, method: str, user=None, paid_at=None, allow_overpayment: bool = False,
    **extra,
) -> Payment:
    """To'lovni yozadi. Mijoz to'lovi (oldindan / qolgan) faqat faol buyurtmaga, kelajak sanasiz va
    (aniq ruxsat berilmasa) qolgan qarzdan oshmasligi kerak. Qaytarish to'lovi ichki servislardan yoziladi."""
    if amount <= 0:
        raise ValidationError(_("The amount must be greater than zero."))
    paid_at = paid_at or timezone.localdate()
    if paid_at > timezone.localdate():
        raise ValidationError(_("The payment date cannot be in the future."))
    # Buyurtma qatori qulflanadi: parallel to'lovlar qarzni bir vaqtda "ko'rmasin"
    order = Order.objects.select_for_update().get(pk=order.pk)
    if kind in CUSTOMER_PAYMENT_KINDS:
        if not order.is_active:
            raise ValidationError(_("Payments cannot be recorded for a closed order."))
        if order.status == Order.Status.AWAITING_CONFIRMATION:
            raise ValidationError(_("Confirm the order first, then record the payment."))
        if amount > order.balance_due and not allow_overpayment:
            raise ValidationError(
                _("The amount is more than the balance due (%(due)s so'm). Check the amount or confirm the "
                  "overpayment.") % {"due": format_amount(order.balance_due)}
            )
    return Payment.objects.create(
        order=order,
        kind=kind,
        amount=amount,
        method=method,
        paid_at=paid_at,
        created_by=user,
        **extra,
    )


@transaction.atomic
def void_payment(payment: Payment, reason: str, user=None) -> Payment:
    """Xato yozilgan mijoz to'lovini bekor qiladi (o'chirilmaydi — "bekor qilindi" holati va sababi qoladi).

    Oldindan to'lov tasdiqlangan, lekin qism hali buyurtma qilinmagan bo'lsa va qolgan to'lovlar oldindan
    to'lovga yetmasa — buyurtma "Oldindan to'lov kutilmoqda" ga qaytadi. Keyingi bosqichlarda holat
    o'zgarmaydi (qism allaqachon yo'lda), qarz esa ochiq ko'rinadi. Mijozga xabar yuborilmaydi."""
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError(_("Write the reason."))
    order = Order.objects.select_for_update().get(pk=payment.order_id)
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    if payment.kind not in CUSTOMER_PAYMENT_KINDS:
        raise ValidationError(_("Refund payments cannot be cancelled here."))
    if payment.status == Payment.Status.CANCELLED:
        raise ValidationError(_("The payment has already been cancelled."))
    if not order.is_active:
        raise ValidationError(_("Payments of a closed order cannot be changed."))
    payment.status = Payment.Status.CANCELLED
    who = f" ({user})" if user else ""
    payment.note = (f"{payment.note} · " if payment.note else "") + _("Cancelled: %(reason)s") % {
        "reason": reason
    } + who
    payment.note = payment.note[:255]
    payment.save(update_fields=["status", "note"])
    if order.status == Order.Status.ADVANCE_RECEIVED and order.amount_paid < order.advance_amount:
        order.advance_paid_at = order.expected_from = order.expected_to = None
        order.save(update_fields=["advance_paid_at", "expected_from", "expected_to", "updated_at"])
        note = _("Payment cancelled: %(reason)s") % {"reason": reason}
        max_length = OrderStatusLog._meta.get_field("note").max_length
        _apply_status(order, Order.Status.AWAITING_ADVANCE, user, note[:max_length], False)
    return payment


def order_lead_days(order: Order) -> tuple[int | None, int | None]:
    """Buyurtma uchun olib kelish muddati (ish kuni): tanlangan variantlarda yozilgan muddatlarning eng
    kattasi (qismlar birga keladi, mijoz variantda shu muddatni ko'rgan). Variant bo'lmasa — sozlamadagi."""
    pairs = [
        (item.quote.lead_time_min, item.quote.lead_time_max)
        for item in order.items.select_related("quote")
        if item.quote_id
    ]
    if not pairs:
        return None, None
    return max(p[0] for p in pairs), max(p[1] for p in pairs)


def expected_range(order: Order, start):
    lead_min, lead_max = order_lead_days(order)
    return lead_time_range(start, min_days=lead_min, max_days=lead_max)


@transaction.atomic
def confirm_advance(order: Order, user=None, paid_on=None, allow_partial: bool = False) -> Order:
    """Oldindan to'lov qabul qilinganini tasdiqlaydi va kutilayotgan sana oralig'ini hisoblaydi
    (olib kelish muddati oldindan to'lov kunidan, bayramlarsiz).

    Tasdiqlashdan oldin mijoz to'lagan barcha summa (tur "qolgan to'lov" deb tanlangan bo'lsa ham)
    oldindan to'lov hisoblanadi — `Order.advance_due` bilan bir xil ta'rif."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if order.status == Order.Status.AWAITING_CONFIRMATION:
        raise ValidationError(_("Confirm the order first, then record the payment."))
    if order.status != Order.Status.AWAITING_ADVANCE:
        raise ValidationError(_("The advance payment has already been confirmed."))
    paid = order.amount_paid
    if paid <= 0:
        raise ValidationError(_("No payment has been recorded yet. Record the payment first."))
    if paid < order.advance_amount and not allow_partial:
        raise ValidationError(
            _("Advance payments received: %(paid)s so'm, required: %(need)s so'm.")
            % {"paid": format_amount(paid), "need": format_amount(order.advance_amount)}
        )
    last_payment = order.payments.filter(
        kind__in=CUSTOMER_PAYMENT_KINDS, status=Payment.Status.CONFIRMED
    ).order_by("-paid_at").first()
    today = timezone.localdate()
    if paid_on and paid_on > today:
        raise ValidationError(_("The date cannot be in the future."))
    if paid_on and last_payment and paid_on < last_payment.paid_at:
        raise ValidationError(
            _("The date cannot be earlier than the last payment (%(date)s).")
            % {"date": last_payment.paid_at.strftime("%d.%m.%Y")}
        )
    order.advance_paid_at = paid_on or (last_payment.paid_at if last_payment else today)
    order.expected_from, order.expected_to = expected_range(order, order.advance_paid_at)
    order.save(update_fields=["advance_paid_at", "expected_from", "expected_to", "updated_at"])
    _apply_status(order, Order.Status.ADVANCE_RECEIVED, user, "", True)
    return order


# --- Bekor qilish ------------------------------------------------------------------


@dataclass
class CancellationCalc:
    advance_paid: int
    travel_costs: int
    commission_percent: int
    commission_amount: int
    refund_amount: int
    shortfall: int  # ushlab qolinadigan summa to'langandan oshgan qismi (undirilmaydi — taxminiy qoida)
    pending_claims: int = 0  # tasdiq kutayotgan "To'ladim" xabarlari — bor bo'lsa bekor qilib bo'lmaydi


def calculate_cancellation(order: Order, travel_costs: int, customer_initiated: bool = True) -> CancellationCalc:
    """qaytariladigan summa = oldindan to'lov − yo'lkira − umumiy tovar summasi × 20%, 0 dan kam emas.

    Oldindan to'lov hali olinmagan bo'lsa yoki bekor qilish mijoz tashabbusi bo'lmasa — komissiya yo'q.
    """
    settings = BusinessSettings.get()
    paid = order.amount_paid - order.amount_refunded
    travel_costs = max(0, int(travel_costs or 0))
    if customer_initiated and paid > 0:
        percent = settings.cancellation_commission_percent
        commission = percent_of(order.goods_total, percent)
    else:
        percent, commission = 0, 0
        if not customer_initiated:
            travel_costs = 0
    withheld = travel_costs + commission
    refund = max(0, paid - withheld)
    return CancellationCalc(
        advance_paid=paid,
        travel_costs=travel_costs,
        commission_percent=percent,
        commission_amount=commission,
        refund_amount=refund,
        shortfall=max(0, withheld - paid),
        pending_claims=pending_claims_count(order),
    )


@transaction.atomic
def cancel_order(order: Order, reason: str, travel_costs: int, user=None, customer_initiated: bool = True):
    order = Order.objects.select_for_update().get(pk=order.pk)
    if not order.is_cancellable:
        raise ValidationError(_("This order cannot be cancelled."))
    ensure_no_pending_claims(order)
    calc = calculate_cancellation(order, travel_costs, customer_initiated)
    cancellation = OrderCancellation.objects.create(
        order=order,
        reason=reason,
        initiated_by_customer=customer_initiated,
        advance_paid=calc.advance_paid,
        travel_costs=calc.travel_costs,
        commission_percent=calc.commission_percent,
        commission_amount=calc.commission_amount,
        refund_amount=calc.refund_amount,
        created_by=user,
    )
    _apply_status(order, Order.Status.CANCELLED, user, reason, True)
    return cancellation


@transaction.atomic
def mark_cancellation_refunded(cancellation: OrderCancellation, method: str, user=None) -> OrderCancellation:
    # Qulf: avval buyurtma, keyin bekor qilish yozuvi; holat qulfdan KEYIN tekshiriladi (ikki marta bosish,
    # parallel so'rovlar — pul faqat bir marta yoziladi)
    Order.objects.select_for_update().get(pk=cancellation.order_id)
    cancellation = OrderCancellation.objects.select_for_update().select_related("order").get(pk=cancellation.pk)
    if cancellation.refunded_at:
        raise ValidationError(_("The refund has already been recorded."))
    if cancellation.refund_amount > 0:
        record_payment(cancellation.order, Payment.Kind.REFUND, cancellation.refund_amount, method, user)
    cancellation.refunded_at = timezone.now()
    cancellation.save(update_fields=["refunded_at"])
    return cancellation


# --- Qaytarish ---------------------------------------------------------------------


def return_deadline_for(order: Order):
    if not order.handed_over_at:
        return None
    return return_deadline(order.handed_over_at)


def can_request_return(order: Order) -> bool:
    deadline = return_deadline_for(order)
    return order.status == Order.Status.COMPLETED and deadline is not None and timezone.localdate() <= deadline


def return_commission_percent(reason: str, settings: BusinessSettings | None = None) -> int:
    settings = settings or BusinessSettings.get()
    if reason == ReturnRequest.Reason.CUSTOMER_ERROR:
        return settings.return_commission_percent
    if reason == ReturnRequest.Reason.MANAGER_ERROR:
        return settings.manager_error_return_commission_percent
    return 0  # nuqsonli qism — to'liq qaytariladi


# Hisob-kitob natijasidagi ReturnRequest maydonlari (qolgan kalitlar faqat ko'rsatish uchun)
RETURN_CALC_FIELDS = (
    "base_amount", "shipping_amount", "commission_percent", "commission_base", "commission_withheld_before",
    "commission_amount", "refund_amount",
)


def _prior_returns(order_id: int, ret: ReturnRequest | None = None):
    """Komissiya va olib kelish ulushini taqsimlashda `ret` dan "oldin" turgan qaytarishlar.

    Taqsimot tartibi: avval pul qaytarilganlari (ular o'zgarmaydi — yaratilgan vaqtidan qat'i nazar), keyin
    qolganlari yaratilgan tartibda. Rad etilganlari va `ret` ning o'zi kirmaydi. `ret` yangi (saqlanmagan)
    bo'lsa — barcha rad etilmagan qaytarishlar (yangisi eng oxirgi bo'ladi)."""
    qs = ReturnRequest.objects.filter(order_item__order_id=order_id).exclude(status=ReturnRequest.Status.REJECTED)
    if ret is not None and ret.pk:
        qs = qs.exclude(pk=ret.pk).filter(
            Q(status=ReturnRequest.Status.REFUNDED)
            | Q(created_at__lt=ret.created_at)
            | Q(created_at=ret.created_at, pk__lt=ret.pk)
        )
    return qs


def return_commission_withheld(order: Order, before: ReturnRequest | None = None) -> int:
    """Buyurtmaning rad etilmagan qaytarishlarida ushlab qolingan komissiya yig'indisi.

    `before` berilsa — taqsimotda undan oldin turganlari (`_prior_returns`), shu qaytarishning o'zi kirmaydi.
    """
    return _prior_returns(order.pk, before).aggregate(s=Sum("commission_amount"))["s"] or 0


def return_commission_split(amount: int, commission_base: int, percent, withheld_before: int = 0):
    """(to'liq komissiya, hozir ushlanadigan komissiya, qaytariladigan summa).

    Ushlanadigan komissiya = asos × foiz − oldin ushlangan; u qaytarilayotgan summadan oshmaydi,
    shuning uchun qaytariladigan summa hech qachon manfiy bo'lmaydi.
    """
    nominal = percent_of(commission_base, percent)
    commission = min(amount, max(0, nominal - withheld_before))
    return nominal, commission, amount - commission


def return_shipping_share(order_item: OrderItem, quantity: int, reason: str,
                          settings: BusinessSettings | None = None, ret: ReturnRequest | None = None) -> int:
    """Qaytarishda qaytariladigan olib kelish narxi: faqat nuqson yoki menejer xatosida va sozlama yoqilgan
    bo'lsa — qatordagi olib kelish narxining qaytarilayotgan donalarga to'g'ri keladigan ulushi.
    Mijoz xatosida olib kelish narxi qaytarilmaydi.

    Ulush yig'ma (kumulyativ) hisoblanadi: `olib kelish × (oldingi + shu donalar) // jami − olib kelish ×
    oldingi donalar // jami` — qatorni bir nechta qaytarishda donalab qaytarganda ham jami qaytarilgan
    olib kelish narxi qator narxiga aynan teng bo'ladi (so'm yo'qolmaydi). Qatordagi oxirgi donalarni
    qaytarayotgan qaytarish (oldingilari ham nuqson / menejer xatosi bo'lsa) qoldiqni oladi."""
    settings = settings or BusinessSettings.get()
    if reason == ReturnRequest.Reason.CUSTOMER_ERROR or not settings.refund_shipping_on_defect:
        return 0
    shipping = order_item.shipping_price or 0
    total_qty = order_item.quantity
    if shipping <= 0 or total_qty <= 0:
        return 0
    prior = list(
        _prior_returns(order_item.order_id, ret).filter(order_item_id=order_item.pk)
        .values_list("quantity", "reason", "shipping_amount")
    )
    before_qty = min(total_qty, sum(q for q, _r, _s in prior))
    after_qty = min(total_qty, before_qty + quantity)
    if after_qty >= total_qty and all(r != ReturnRequest.Reason.CUSTOMER_ERROR for _q, r, _s in prior):
        return max(0, shipping - sum(s for _q, _r, s in prior))
    return shipping * after_qty // total_qty - shipping * before_qty // total_qty


def calculate_return(order_item: OrderItem, quantity: int, reason: str, ret: ReturnRequest | None = None,
                     settings: BusinessSettings | None = None) -> dict:
    """Qaytarishda ushlab qolinadigan komissiya va qaytariladigan summa.

    Biznes egasi qarori (2026-12-16): mijoz xatosida komissiya **buyurtmaning umumiy tovar summasidan**
    olinadi (yetkazishsiz). Komissiya buyurtma bo'yicha bir marta ushlanadi: bir nechta qaytarishda
    jami ushlangan komissiya `tovar summasi × foiz` dan oshmaydi. Qaytariladigan summa 0 dan kam bo'lmaydi.
    Sozlamada "qism narxidan" tanlansa — eski qoida: komissiya qaytarilayotgan qism narxidan.
    Olib kelish narxi komissiya asosiga kirmaydi; nuqson / menejer xatosida (`refund_shipping_on_defect`)
    qismning olib kelish ulushi ham qaytariladi (`shipping_amount`), mijoz xatosida — qaytarilmaydi.
    `ret` — qayta hisoblanayotgan mavjud qaytarish: "oldin ushlangan" — taqsimotda undan oldin turgan
    qaytarishlarniki (`_prior_returns`), uning o'zi kirmaydi.
    """
    settings = settings or BusinessSettings.get()
    goods_amount = order_item.price * quantity
    shipping_amount = return_shipping_share(order_item, quantity, reason, settings, ret=ret)
    amount = goods_amount + shipping_amount
    percent = return_commission_percent(reason, settings)
    if settings.return_commission_base == BusinessSettings.ReturnCommissionBase.GOODS_TOTAL:
        commission_base = order_item.order.goods_total
        withheld_before = return_commission_withheld(order_item.order, before=ret)
    else:
        commission_base = goods_amount  # olib kelish narxi komissiya asosiga kirmaydi
        withheld_before = 0
    nominal, commission, refund = return_commission_split(amount, commission_base, percent, withheld_before)
    return {
        "base_amount": goods_amount,
        "shipping_amount": shipping_amount,
        "commission_percent": percent,
        "commission_base": commission_base,
        "commission_withheld_before": withheld_before,
        "commission_amount": commission,
        "refund_amount": refund,
        # Ko'rsatish uchun
        "commission_nominal": nominal,
        "no_refund": refund == 0 and commission > 0,
    }


def _apply_return_calc(ret: ReturnRequest, calc: dict):
    for key in RETURN_CALC_FIELDS:
        setattr(ret, key, calc[key])


def _reallocate_returns(order_id: int, settings: BusinessSettings | None = None) -> None:
    """Buyurtmaning pul hali qaytarilmagan barcha (rad etilmagan) qaytarishlarini yaratilgan tartibda qayta
    hisoblaydi. Qaytarish yaratilganda, qaror qilinganda (sababi o'zgarsa ham) va pul qaytarilganda chaqiriladi
    — qarorlar qaysi tartibda qilinishidan qat'i nazar, komissiya buyurtma bo'yicha bir marta ushlanadi:
    jami = min(tovar summasi × foiz, qaytarilayotgan summalar yig'indisi). Pul qaytarilganlari o'zgarmaydi
    (ular taqsimotda birinchi turadi), farq faqat hali qaytarilmaganlarida to'g'rilanadi.
    Chaqiruvchi buyurtma qatorini qulflagan bo'lishi kerak."""
    settings = settings or BusinessSettings.get()
    open_returns = (
        ReturnRequest.objects.select_for_update(of=("self",))
        .filter(order_item__order_id=order_id)
        .exclude(status__in=(ReturnRequest.Status.REJECTED, ReturnRequest.Status.REFUNDED))
        .select_related("order_item", "order_item__order")
        .order_by("created_at", "pk")
    )
    for other in open_returns:
        calc = calculate_return(other.order_item, other.quantity, other.reason, ret=other, settings=settings)
        changed = [key for key in RETURN_CALC_FIELDS if getattr(other, key) != calc[key]]
        if changed:
            for key in changed:
                setattr(other, key, calc[key])
            other.save(update_fields=changed)


def return_preview(order: Order, settings: BusinessSettings | None = None) -> dict:
    """Mijozning qaytarish sahifasi uchun: "o'z xatom" sababida har bir qism bo'yicha qaytariladigan summa."""
    settings = settings or BusinessSettings.get()
    reason = ReturnRequest.Reason.CUSTOMER_ERROR
    percent = return_commission_percent(reason, settings)
    by_goods_total = settings.return_commission_base == BusinessSettings.ReturnCommissionBase.GOODS_TOTAL
    withheld = return_commission_withheld(order) if by_goods_total else 0
    rows = []
    for item in order.items.all():
        available = item.quantity - item.returned_quantity
        if available > 0:
            rows.append({"item": item, "quantity": available,
                         "calc": calculate_return(item, available, reason, settings=settings)})
    return {
        "percent": percent,
        "by_goods_total": by_goods_total,
        "goods_total": order.goods_total,
        "nominal": percent_of(order.goods_total, percent) if by_goods_total else None,
        "withheld": withheld,
        "remaining": max(0, percent_of(order.goods_total, percent) - withheld) if by_goods_total else None,
        "rows": rows,
    }


def _zero_refund_error(calc: dict) -> ValidationError:
    return ValidationError(
        _("The commission (%(commission)s so'm) is not less than the amount of the returned part "
          "(%(amount)s so'm), so nothing will be refunded for this return. "
          "If you still want to return the part, tick the confirmation box and send the request again.")
        % {"commission": format_amount(calc["commission_amount"]), "amount": format_amount(calc["base_amount"])},
        code="zero_refund",
    )


@transaction.atomic
def create_return_request(order_item: OrderItem, quantity: int, reason: str, description: str = "", photo=None,
                          by_manager: bool = False, confirm_zero_refund: bool = True) -> ReturnRequest:
    """`confirm_zero_refund=False` — qaytariladigan summa 0 bo'lsa so'rov yaratilmaydi (mijoz avval ogohlantiriladi)."""
    # Buyurtma va qism qatori qulflanadi: qaytarilishi mumkin bo'lgan son va ushlangan komissiya
    # parallel so'rovlarda buzilmasin
    order = Order.objects.select_for_update().get(pk=order_item.order_id)
    order_item = OrderItem.objects.select_for_update().select_related("order").get(pk=order_item.pk)
    if not by_manager and not can_request_return(order):
        raise ValidationError(_("The return period for this order has ended."))
    if order.status != Order.Status.COMPLETED:
        raise ValidationError(_("Only completed orders can be returned."))
    available = order_item.quantity - order_item.returned_quantity
    if quantity < 1 or quantity > available:
        raise ValidationError(_("You can return at most %(n)s pcs.") % {"n": available})
    calc = calculate_return(order_item, quantity, reason)
    if calc["no_refund"] and not confirm_zero_refund:
        raise _zero_refund_error(calc)
    ret = ReturnRequest(order_item=order_item, quantity=quantity, reason=reason, description=description)
    if photo:
        ret.photo = photo
    _apply_return_calc(ret, calc)
    ret.save()
    _reallocate_returns(order.pk)
    ret.refresh_from_db()
    from apps.notifications import services as notify

    notify.return_requested(ret)
    return ret


@transaction.atomic
def decide_return(ret: ReturnRequest, approve: bool, reason: str | None = None, user=None, note: str = ""):
    order = Order.objects.select_for_update().get(pk=ret.order_item.order_id)
    ret = ReturnRequest.objects.select_for_update().select_related("order_item", "order_item__order").get(pk=ret.pk)
    if ret.status != ReturnRequest.Status.REQUESTED:
        raise ValidationError(_("A decision has already been made on this return."))
    if reason:
        ret.reason = reason
    # Rad etilgani taqsimotga kirmaydi — uning summasi faqat ko'rsatish uchun (shu sabab bo'yicha) hisoblanadi
    _apply_return_calc(ret, calculate_return(ret.order_item, ret.quantity, ret.reason, ret=ret))
    ret.status = ReturnRequest.Status.APPROVED if approve else ReturnRequest.Status.REJECTED
    ret.decided_by = user
    ret.decided_at = timezone.now()
    ret.manager_note = note
    ret.save()
    # Qaror tartibidan qat'i nazar: buyurtmaning barcha ochiq qaytarishlari (shu jumladan tasdiqlanganlari)
    # qayta taqsimlanadi — rad etish yoki sabab o'zgarishi oldingi / keyingi qaytarishlar komissiyasiga ta'sir qiladi
    _reallocate_returns(order.pk)
    ret.refresh_from_db()
    from apps.notifications import services as notify

    notify.return_decided(ret)
    return ret


@transaction.atomic
def mark_return_refunded(ret: ReturnRequest, method: str, user=None):
    Order.objects.select_for_update().get(pk=ret.order_item.order_id)
    ret = ReturnRequest.objects.select_for_update().select_related("order_item", "order_item__order").get(pk=ret.pk)
    if ret.status != ReturnRequest.Status.APPROVED:
        raise ValidationError(_("Only an approved return can be refunded."))
    order = ret.order_item.order
    if ret.refund_amount > 0:
        record_payment(order, Payment.Kind.REFUND, ret.refund_amount, method, user)
    ret.status = ReturnRequest.Status.REFUNDED
    ret.refunded_at = timezone.now()
    ret.save(update_fields=["status", "refunded_at"])
    # Endi bu qaytarish o'zgarmas: qolgan ochiq qaytarishlar taqsimoti shunga moslanadi
    _reallocate_returns(order.pk)
    # Barcha qismlar to'liq qaytarilgan bo'lsa — buyurtma "qaytarildi"
    def refunded_quantity(item):
        return sum(item.returns.filter(status=ReturnRequest.Status.REFUNDED).values_list("quantity", flat=True))

    all_returned = all(refunded_quantity(item) >= item.quantity for item in order.items.all())
    if all_returned and order.status == Order.Status.COMPLETED:
        _apply_status(order, Order.Status.RETURNED, user, "", True)
    return ret


# --- Katalogni boyitish ------------------------------------------------------------


@transaction.atomic
def add_item_to_catalog(
    order_item: OrderItem, show_in_catalog: bool = True, category=None, brand_name: str = "", part_number: str = "",
) -> Part:
    """Yakunlangan buyurtmadagi qismni katalogga qo'shadi (brend + raqam bo'yicha), moslik va analog bilan.

    Qatorda brend yoki raqam yozilmagan bo'lsa, menejer ularni shu yerda kiritadi (`brand_name`, `part_number`)
    — bo'sh maydonlar to'ldiriladi va qatorga saqlanadi."""
    changed = []
    if brand_name.strip() and not order_item.brand_name:
        order_item.brand_name = brand_name.strip()[:100]
        changed.append("brand_name")
    if part_number.strip() and not order_item.part_number:
        order_item.part_number = part_number.strip()[:64]
        changed.append("part_number")
    if not order_item.part_number or not order_item.brand_name:
        raise ValidationError(_("Brand and part number are required to add a part to the catalog."))
    if changed:
        order_item.save(update_fields=changed)
    brand, _created = Brand.objects.get_or_create(
        name__iexact=order_item.brand_name.strip(),
        defaults={"name": order_item.brand_name.strip(), "is_original": order_item.kind == Quote.Kind.ORIGINAL},
    )
    clean = clean_part_number(order_item.part_number)
    part = Part.objects.filter(brand=brand, number_clean=clean).first()
    if part is None:
        part = Part(brand=brand, number=order_item.part_number, name=order_item.name, category=category)
        part.show_in_catalog = show_in_catalog
        part.save()
    elif show_in_catalog and not part.show_in_catalog:
        part.show_in_catalog = True
        part.save(update_fields=["show_in_catalog", "updated_at"])

    inquiry = order_item.order.inquiry
    if inquiry and inquiry.make_id:
        fitment_exists = PartFitment.objects.filter(
            part=part, make_id=inquiry.make_id, model_id=inquiry.model_id, vin=inquiry.vin or ""
        ).exists()
        if not fitment_exists:
            PartFitment.objects.create(
                part=part,
                make_id=inquiry.make_id,
                model_id=inquiry.model_id,
                modification_id=inquiry.modification_id,
                year_from=inquiry.year,
                year_to=inquiry.year,
                vin=inquiry.vin or "",
                note=order_item.order.number,
            )
    # So'ralgan original raqam va olib kelingan analog bog'lanadi
    requested_number = order_item.quote.item.part_number if order_item.quote_id else ""
    if requested_number and clean_part_number(requested_number) != clean:
        for original in Part.objects.filter(number_clean=clean_part_number(requested_number)):
            link_analogs(original, part, source="order")

    if order_item.part_id != part.pk:
        order_item.part = part
        order_item.save(update_fields=["part"])
    if order_item.quote_id and order_item.quote.part_id != part.pk:
        Quote.objects.filter(pk=order_item.quote_id).update(part=part)
    return part
