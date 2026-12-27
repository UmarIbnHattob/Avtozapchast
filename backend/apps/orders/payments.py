"""Statik QR orqali to'lov: mijozning "To'ladim" xabari (chek bilan) va menejer tasdig'i.

Onlayn to'lov integratsiyasi hozircha yo'q (egasi qarori, 2026-12-16). Mijoz Click / Payme / Uzum yoki bank
ilovasida statik QR ni skanerlaydi, summani o'zi kiritadi va to'laydi, keyin chekni yuklaydi (`PaymentClaim`).
Xabar menejer tasdiqlaguncha to'langan summaga **qo'shilmaydi**: tasdiqlanganda oddiy `record_payment`
qoidalari bilan `Payment` (CONFIRMED) yoziladi — yopiq buyurtma, ortiqcha to'lov va qulflar o'sha yerda.
"""

import datetime as dt
from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.models import BusinessSettings
from apps.core.utils import format_amount

from .models import Order, Payment, PaymentClaim, PaymentQR
from .services import confirm_advance, record_payment

# Qolgan to'lov qism O'zbekistonga kelgandan keyin, topshirish / jo'natishdan oldin to'lanadi (docs/03)
REMAINING_DUE_STATUSES = {Order.Status.ARRIVED, Order.Status.SHIPPED_TO_REGION, Order.Status.READY_FOR_PICKUP}
# Bitta buyurtmada bir vaqtda kutilayotgan xabarlar soni (spamdan himoya)
MAX_PENDING_CLAIMS = 3
# Shu vaqt ichida aynan shu summali kutilayotgan xabar bo'lsa — takroriy yuborish deb hisoblanadi
DUPLICATE_WINDOW = dt.timedelta(minutes=10)


@dataclass
class PaymentDue:
    kind: str  # Payment.Kind.ADVANCE yoki REMAINING
    amount: int  # hozir to'lanishi kerak bo'lgan summa (tasdiqlangan to'lovlar hisobga olingan)
    pending: int  # tasdiqlanishini kutayotgan xabarlar summasi
    to_pay: int  # kutilayotganlardan keyin qolgan summa — mijozga shu ko'rsatiladi
    minimum: int  # majburiy qism: oldindan to'lovda eng kam summa (mijoz ko'proq tanlagan bo'lishi mumkin)
    max_claim: int  # bitta xabarda ko'rsatish mumkin bo'lgan eng katta summa (qolgan qarz − kutilayotganlar)

    @property
    def is_advance(self) -> bool:
        return self.kind == Payment.Kind.ADVANCE


def active_qrs():
    return list(PaymentQR.objects.filter(is_active=True))


def pending_claims_total(order: Order) -> int:
    return (
        order.payment_claims.filter(status=PaymentClaim.Status.PENDING).aggregate(s=Sum("amount"))["s"] or 0
    )


def payment_due(order: Order) -> PaymentDue | None:
    """Mijoz hozir to'lashi kerak bo'lgan summa yoki None (to'lov kutilmaydi).

    - menejer hali tasdiqlamagan → to'lov so'ralmaydi;
    - oldindan to'lov kutilmoqda → oldindan to'lovning to'lanmagan qismi (mijoz "Boshqa summa" ni tanlagan bo'lsa — o'sha);
    - qism yetib kelgan / jo'natilgan / olib ketishga tayyor → qolgan qarz.
    Faqat tasdiqlangan to'lovlar to'langan hisoblanadi; kutilayotgan xabarlar alohida ko'rsatiladi."""
    if not order.is_active:
        return None
    if order.status == Order.Status.AWAITING_ADVANCE:
        kind, minimum = Payment.Kind.ADVANCE, order.advance_due
        # Eng kam summa to'langan bo'lsa mijozdan yana so'ralmaydi — menejer tasdiqlashi kifoya
        amount = max(minimum, order.planned_advance - order.amount_paid) if minimum else 0
    elif order.status in REMAINING_DUE_STATUSES:
        kind, amount = Payment.Kind.REMAINING, order.balance_due
        minimum = amount
    else:
        return None
    if amount <= 0:
        return None
    pending = pending_claims_total(order)
    return PaymentDue(
        kind=kind,
        amount=amount,
        pending=pending,
        to_pay=0 if pending >= minimum else amount - pending,
        minimum=minimum,
        max_claim=max(0, order.balance_due - pending),
    )


@transaction.atomic
def create_payment_claim(
    order: Order, amount: int, qr: PaymentQR | None = None, receipt=None, comment: str = "",
) -> PaymentClaim:
    """Mijozning "To'ladim" xabarini yozadi va menejerlarga xabar beradi.

    Takroriy yuborish (shu summa bilan yaqinda yuborilgan kutilayotgan xabar) `code="duplicate"` bilan rad etiladi."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    due = payment_due(order)
    if due is None:
        raise ValidationError(_("No payment is expected for this order right now."), code="not_due")
    if amount is None or amount <= 0:
        raise ValidationError(_("The amount must be greater than zero."), code="amount")
    if BusinessSettings.get().payment_receipt_required and not receipt:
        raise ValidationError(_("Attach a screenshot of the payment receipt."), code="receipt")
    if qr is not None and not qr.is_active:
        raise ValidationError(_("Choose the app you paid with."), code="qr")
    pending = order.payment_claims.filter(status=PaymentClaim.Status.PENDING)
    if pending.filter(amount=amount, created_at__gte=timezone.now() - DUPLICATE_WINDOW).exists():
        raise ValidationError(
            _("This payment has already been reported and is waiting for confirmation."), code="duplicate"
        )
    if pending.count() >= MAX_PENDING_CLAIMS:
        raise ValidationError(
            _("Several payments are already waiting for confirmation. Please wait for the manager or contact us."),
            code="too_many",
        )
    if amount > due.max_claim:
        raise ValidationError(
            _("The amount is more than the amount left to pay (%(due)s so'm).") % {"due": format_amount(due.max_claim)},
            code="amount",
        )
    claim = PaymentClaim.objects.create(
        order=order,
        amount=amount,
        qr=qr,
        method=qr.payment_method if qr else Payment.Method.CARD_TRANSFER,
        receipt=receipt or "",
        comment=(comment or "").strip()[:300],
    )
    from apps.notifications import services as notify

    notify.payment_claim_created(claim)
    return claim


def _lock_pending(claim: PaymentClaim) -> tuple[Order, PaymentClaim]:
    # Avval buyurtma, keyin xabar — record_payment / void_payment bilan bir xil tartib (deadlock bo'lmasin)
    order = Order.objects.select_for_update().get(pk=claim.order_id)
    claim = PaymentClaim.objects.select_for_update().get(pk=claim.pk)
    if claim.status != PaymentClaim.Status.PENDING:
        raise ValidationError(_("A decision has already been made on this payment."), code="decided")
    return order, claim


@transaction.atomic
def confirm_payment_claim(
    claim: PaymentClaim, user=None, amount: int | None = None, paid_at=None, allow_overpayment: bool = False,
) -> Payment:
    """Chek tekshirilgach to'lovni tasdiqlaydi: `record_payment` orqali CONFIRMED to'lov yoziladi.

    Turi joriy qoidalar bo'yicha: oldindan to'lov tasdiqlanmagan bo'lsa — oldindan to'lov, aks holda — qolgan
    to'lov. `amount` — chekda ko'ringan haqiqiy summa (mijoz yozganidan farq qilsa menejer tuzatadi)."""
    order, claim = _lock_pending(claim)
    kind = Payment.Kind.ADVANCE if order.status == Order.Status.AWAITING_ADVANCE else Payment.Kind.REMAINING
    paid_at = paid_at or timezone.localdate(claim.created_at)
    payment = record_payment(
        order, kind, amount or claim.amount, claim.method, user=user, paid_at=paid_at,
        allow_overpayment=allow_overpayment,
        note=(_("QR payment: %(app)s") % {"app": claim.app_label})[:255],
    )
    claim.status = PaymentClaim.Status.CONFIRMED
    claim.payment = payment
    claim.decided_by = user
    claim.decided_at = timezone.now()
    claim.save(update_fields=["status", "payment", "decided_by", "decided_at"])
    from apps.notifications import services as notify

    notify.payment_claim_confirmed(claim)
    return payment


@transaction.atomic
def reject_payment_claim(claim: PaymentClaim, reason: str, user=None) -> PaymentClaim:
    """Pul tushmagan / chek mos kelmagan xabarni rad etadi; mijozga sabab bilan xabar boradi."""
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError(_("Write the reason."), code="reason")
    _order, claim = _lock_pending(claim)
    claim.status = PaymentClaim.Status.REJECTED
    claim.reject_reason = reason[:300]
    claim.decided_by = user
    claim.decided_at = timezone.now()
    claim.save(update_fields=["status", "reject_reason", "decided_by", "decided_at"])
    from apps.notifications import services as notify

    notify.payment_claim_rejected(claim)
    return claim


def confirm_advance_if_covered(order: Order, user=None, paid_on=None) -> Order | None:
    """Oldindan to'lov to'liq qoplangan bo'lsa uni tasdiqlaydi (menejer "oldindan to'lovni ham tasdiqlash"
    belgisini qo'yganda). Qoplanmagan bo'lsa None qaytaradi."""
    order.refresh_from_db()
    if order.status != Order.Status.AWAITING_ADVANCE or order.advance_due > 0:
        return None
    return confirm_advance(order, user=user, paid_on=paid_on)
