"""Avtomatik eslatmalar: menejerga — javobsiz qolgan ishlar, mijozga — javob berilmagan narxlar.

Qoidalar (vaqtlari "Biznes sozlamalari → Eslatmalar" da):
- faqat belgilangan soatlar ichida yuboriladi (tunda to'plangan ishlar ertalab bitta xabarda boradi);
- menejerga hamma ish bitta xabarda; so'rov kimgadir biriktirilgan bo'lsa — faqat o'sha xodimga;
- bitta narsa haqida menejerga ko'pi bilan MANAGER_MAX marta;
- mijozga bitta narx yuborishdan keyin ko'pi bilan ikkita xabar: javob so'rash va muddat tugashidan oldin.
  SMS yuborilmaydi; Telegrami yo'q mijoz menejer xabarida "qo'ng'iroq qiling" ro'yxatida chiqadi.
"""

import datetime as dt
import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import transaction
from django.db.models import Max
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from apps.core.models import BusinessSettings

from . import services as notify
from .models import ReminderLog

logger = logging.getLogger(__name__)

Kind = ReminderLog.Kind

MANAGER_MAX = 3  # bitta narsa haqida menejerga eng ko'p eslatma
LINES_PER_KIND = 10  # bitta xabarda har turdan ko'rsatiladigan qatorlar
BUTTONS_MAX = 6
LOCK_KEY, LOCK_SECONDS = "reminders:lock", 300


def send_due_reminders(now=None) -> int:
    """Vaqti kelgan eslatmalarni yuboradi. Qaytaradi: eslatilgan narsalar soni."""
    biz = BusinessSettings.get()
    now = now or timezone.now()
    if not biz.reminders_enabled or not biz.reminder_from_hour <= timezone.localtime(now).hour < biz.reminder_to_hour:
        return 0
    # Oldingi ishga tushish hali tugamagan bo'lsa — ikki marta yuborilmasin
    if not cache.add(LOCK_KEY, 1, LOCK_SECONDS):
        return 0
    try:
        call_list, customers_sent = _remind_customers(biz, now)
        return customers_sent + _remind_managers(biz, now, call_list)
    finally:
        cache.delete(LOCK_KEY)


def _claim(kind, object_id, since, now, max_count=1, repeat=None) -> bool:
    """Eslatish vaqti kelgan bo'lsa jurnalga yozadi va True qaytaradi. `since` — hozirgi holat boshlangan payt:
    undan oldingi eslatmalar hisobga olinmaydi (masalan, narxlar qayta yuborilgan)."""
    with transaction.atomic():
        log, created = ReminderLog.objects.select_for_update().get_or_create(
            kind=kind, object_id=object_id, defaults={"count": 1, "last_sent_at": now}
        )
        if created:
            return True
        count = log.count if log.last_sent_at >= since else 0
        if count >= max_count or (count and repeat and now - log.last_sent_at < repeat):
            return False
        log.count, log.last_sent_at = count + 1, now
        log.save(update_fields=["count", "last_sent_at"])
        return True


# --- Mijozlar ---------------------------------------------------------------------------------------


def _remind_customers(biz, now) -> tuple[list, int]:
    """Narx yuborilgan, lekin javob yo'q. Qaytaradi: (menejer qo'ng'iroq qilishi kerak bo'lgan so'rovlar, soni)."""
    from apps.inquiries.models import Inquiry

    today = timezone.localdate(now)
    followup_after = dt.timedelta(days=biz.reminder_quote_days)
    inquiries = (
        Inquiry.objects.filter(status=Inquiry.Status.QUOTED, quoted_at__isnull=False)
        .annotate(prices_until=Max("items__quotes__valid_until"))
        .filter(prices_until__gte=today)
        .select_related("customer", "manager", "make", "model")
    )
    call_list, sent = [], 0
    for inquiry in inquiries:
        waited = now - inquiry.quoted_at
        followup = bool(biz.reminder_quote_days) and waited >= followup_after
        # Narxlar hozirgina yuborilgan bo'lsa, "ertaga tugaydi" degan ikkinchi xabar ortiqcha
        expiring = (
            biz.reminder_expiry_enabled and waited >= dt.timedelta(days=1)
            and inquiry.prices_until <= today + dt.timedelta(days=1)
        )
        if not followup and not expiring:
            continue
        if notify.customer_channel(inquiry.customer, inquiry.notify_chat_id, with_sms=False) is None:
            if followup and _claim(Kind.QUOTE_FOLLOWUP, inquiry.pk, inquiry.quoted_at, now):
                call_list.append(inquiry)
            continue
        if expiring:
            if _claim(Kind.QUOTE_EXPIRY, inquiry.pk, inquiry.quoted_at, now):
                if followup:  # ikkalasi bir vaqtga to'g'ri kelsa — bitta xabar yetarli
                    _claim(Kind.QUOTE_FOLLOWUP, inquiry.pk, inquiry.quoted_at, now)
                _send_quote_reminder(inquiry, expiring=True)
                sent += 1
        elif _claim(Kind.QUOTE_FOLLOWUP, inquiry.pk, inquiry.quoted_at, now):
            _send_quote_reminder(inquiry, expiring=False)
            sent += 1
    return call_list, sent


def _send_quote_reminder(inquiry, expiring: bool):
    from apps.core.templatetags.zap import humandate

    def text():
        if expiring:
            return _("The prices for request %(number)s are valid until %(date)s. After that they may change.") % {
                "number": inquiry.number, "date": humandate(inquiry.prices_until)}
        return _(
            "The prices for request %(number)s are waiting for you. Choose an option, or reply to this message "
            "if you have a question."
        ) % {"number": inquiry.number}

    notify.notify_customer(
        inquiry.customer, text, lambda: notify._open_button(_("View prices"), inquiry.get_public_url()),
        extra_chat_id=inquiry.notify_chat_id,
    )


# --- Menejerlar ---------------------------------------------------------------------------------------


def _remind_managers(biz, now, call_list) -> int:
    from apps.inquiries.models import Inquiry
    from apps.orders.models import Order, PaymentClaim

    repeat = dt.timedelta(hours=biz.reminder_repeat_hours)
    limits = {"max_count": MANAGER_MAX if biz.reminder_repeat_hours else 1, "repeat": repeat}
    due: list[tuple[str, object, dt.datetime]] = []  # (tur, obyekt, qachondan beri kutmoqda)

    inquiries = Inquiry.objects.select_related("customer", "manager", "make", "model")
    if biz.reminder_new_minutes:
        cutoff = now - dt.timedelta(minutes=biz.reminder_new_minutes)
        due += [
            (Kind.NEW_INQUIRY, x, x.created_at)
            for x in inquiries.filter(status=Inquiry.Status.NEW, created_at__lte=cutoff).order_by("created_at")
        ]
        due += [
            (Kind.ORDER_CONFIRM, x, x.created_at)
            for x in Order.objects.filter(status=Order.Status.AWAITING_CONFIRMATION, created_at__lte=cutoff)
            .select_related("inquiry__manager").order_by("created_at")
        ]
        due += [
            (Kind.PAYMENT_CLAIM, x, x.created_at)
            for x in PaymentClaim.objects.filter(status=PaymentClaim.Status.PENDING, created_at__lte=cutoff)
            .select_related("order__inquiry__manager").order_by("created_at")
        ]
    if biz.reminder_review_hours:
        cutoff = now - dt.timedelta(hours=biz.reminder_review_hours)
        due += [
            (Kind.REVIEW, x, x.updated_at)
            for x in inquiries.filter(status=Inquiry.Status.IN_REVIEW, updated_at__lte=cutoff).order_by("updated_at")
        ]
    due = [row for row in due if _claim(row[0], row[1].pk, row[2], now, **limits)]
    due += [(Kind.QUOTE_FOLLOWUP, x, x.quoted_at) for x in call_list]
    if not due:
        return 0

    everyone = notify.manager_chat_ids()
    by_chat: dict[int, list] = {}
    for row in due:
        for chat_id in _recipients(_manager_of(row[1]), everyone):
            by_chat.setdefault(chat_id, []).append(row)
    with translation.override(settings.LANGUAGE_CODE):
        for chat_id, rows in by_chat.items():
            notify._enqueue_telegram(chat_id, _digest(rows), _buttons(rows))
    logger.info("Eslatmalar: %s ta ish, %s ta xodimga", len(due), len(by_chat))
    return len(due)


def _manager_of(obj):
    """So'rovga biriktirilgan xodim (buyurtma va to'lovda — so'rovi orqali)."""
    order = getattr(obj, "order", None) or obj
    inquiry = order if hasattr(order, "manager_id") else getattr(order, "inquiry", None)
    return inquiry.manager if inquiry is not None else None


def _recipients(manager, everyone: list[int]) -> list[int]:
    """Biriktirilgan xodim xabar ola olsa — faqat unga, aks holda hammaga."""
    if isinstance(manager, get_user_model()) and manager.telegram_id in everyone and manager.is_active:
        return [manager.telegram_id]
    return everyone


def _titles() -> list[tuple[str, str]]:
    return [
        (Kind.NEW_INQUIRY, _("New requests without an answer")),
        (Kind.REVIEW, _("Under review, prices not sent")),
        (Kind.ORDER_CONFIRM, _("Orders to confirm")),
        (Kind.PAYMENT_CLAIM, _("Payments to check")),
        (Kind.QUOTE_FOLLOWUP, _("Prices sent, no answer — call the customer")),
    ]


def _line(kind, obj, since) -> str:
    from apps.manager.templatetags.manager_tags import age

    if kind == Kind.PAYMENT_CLAIM:
        details = [obj.order.number, notify._som(obj.amount)]
    elif kind == Kind.ORDER_CONFIRM:
        details = [obj.number, notify._som(obj.total)]
    else:
        details = [obj.number, notify._short(obj.vehicle_label, 60)]
        if kind == Kind.QUOTE_FOLLOWUP:
            details.append(obj.customer.phone or obj.customer.instagram_username)
    return "• " + " · ".join(notify._esc(x) for x in (*details, age(since)) if x)


def _digest(rows) -> str:
    from .telegram import truncate_html

    lines = [f"<b>{notify._esc(_('⏰ Waiting for you'))}</b>"]
    for kind, title in _titles():
        group = [row for row in rows if row[0] == kind]
        if not group:
            continue
        lines += ["", f"<b>{notify._esc(title)}: {len(group)}</b>"]
        lines += [_line(*row) for row in group[:LINES_PER_KIND]]
        if len(group) > LINES_PER_KIND:
            lines.append(_("…and %(n)s more") % {"n": len(group) - LINES_PER_KIND})
    return truncate_html("\n".join(lines))


def _buttons(rows) -> list:
    """Har bir ish panelda bitta bosishda ochiladi (bir qatorda ikkitadan)."""
    links = []
    for kind, obj, _since in rows:
        target = obj.order if kind == Kind.PAYMENT_CLAIM else obj
        path = target.get_manager_url() + ("#payments" if kind == Kind.PAYMENT_CLAIM else "")
        button = {"text": target.number, "url": notify._url(path)}
        if button not in links:
            links.append(button)
    links = links[:BUTTONS_MAX]
    return [links[i:i + 2] for i in range(0, len(links), 2)]
