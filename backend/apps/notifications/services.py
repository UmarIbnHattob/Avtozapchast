"""Hodisalar bo'yicha xabarlar: menejerlarga (Telegram) va mijozga (Telegram, bo'lmasa SMS).

Xabarlar tranzaksiya yakunlangandan keyin (on_commit) Celery orqali yuboriladi.
Xabar yuborishdagi xato hech qachon asosiy amalni (so'rov, buyurtma) buzmaydi.
"""

import html
import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import translation
from django.utils.translation import gettext as _

from apps.core.models import BusinessSettings
from apps.core.utils import format_amount, is_uzbek_phone

logger = logging.getLogger(__name__)


def _url(path: str) -> str:
    return settings.SITE_URL + path


def _esc(value) -> str:
    return html.escape(str(value or ""))


def _som(amount) -> str:
    return _("%(amount)s so'm") % {"amount": format_amount(amount)}


def _defer(func, *args):
    def run():
        try:
            func(*args)
        except Exception:  # noqa: BLE001 — xabar xatosi asosiy amalni to'xtatmasligi kerak
            logger.exception("Xabar yuborilmadi: %s", func.__name__)

    transaction.on_commit(run)


def _enqueue_telegram(chat_id, text, buttons=None):
    from .tasks import send_telegram

    send_telegram.delay(chat_id, text, buttons)


def _enqueue_sms(phone, text):
    from .tasks import send_sms

    send_sms.delay(phone, text)


# --- Kimga ----------------------------------------------------------------------------


def manager_chat_ids() -> list[int]:
    User = get_user_model()
    return list(
        User.objects.filter(is_active=True, receives_notifications=True, telegram_id__isnull=False).values_list(
            "telegram_id", flat=True
        )
    )


def notify_managers(text: str, buttons=None):
    for chat_id in manager_chat_ids():
        _enqueue_telegram(chat_id, text, buttons)


def customer_chat_ids(customer, extra_chat_id=None) -> list[int]:
    """Mijozga Telegram xabari boradigan chatlar: tasdiqlangan mijoz akkaunti va yozuvga obuna bo'lgan chat
    (takrorlanmasdan)."""
    chats = []
    for chat_id in (customer.telegram_id if customer else None, extra_chat_id):
        if chat_id and chat_id not in chats:
            chats.append(chat_id)
    return chats


def customer_channel(customer, extra_chat_id=None, with_sms: bool = True) -> str | None:
    """Xabar qaysi kanal orqali yuboriladi: "telegram", "sms" yoki None (hech qayerga)."""
    if customer_chat_ids(customer, extra_chat_id):
        return "telegram"
    if (
        with_sms
        and customer.phone
        and is_uzbek_phone(customer.phone)
        and BusinessSettings.get().sms_notifications_enabled
    ):
        return "sms"
    return None


def notify_customer(customer, text_builder, buttons_builder=None, sms_text_builder=None, extra_chat_id=None):
    """Mijozga uning tilida xabar: Telegram (mijoz akkaunti va/yoki yozuvga obuna chat), aks holda
    (yoqilgan bo'lsa) SMS. Qaytaradi: "telegram", "sms" yoki None — xabar yuborilmadi."""
    language = customer.language or settings.LANGUAGE_CODE
    channel = customer_channel(customer, extra_chat_id, with_sms=bool(sms_text_builder))
    with translation.override(language):
        if channel == "telegram":
            text = text_builder()
            buttons = buttons_builder() if buttons_builder else None
            for chat_id in customer_chat_ids(customer, extra_chat_id):
                _enqueue_telegram(chat_id, text, buttons)
        elif channel == "sms":
            _enqueue_sms(customer.phone, sms_text_builder())
    return channel


def _open_button(label, path):
    return [[{"text": label, "url": _url(path)}]]


# --- So'rovlar ----------------------------------------------------------------------


# Menejer xabaridagi qism nomi va izoh uzunligi (to'liq matn panelda ko'rinadi)
ITEM_NAME_LIMIT = 100
COMMENT_LIMIT = 1000


def _short(value, limit) -> str:
    value = str(value or "")
    return value if len(value) <= limit else value[: limit - 1].rstrip() + "…"


def _inquiry_manager_text(inquiry, title):
    """Menejer uchun so'rov kartasi. Telegram chegarasiga sig'diriladi (HTML buzilmaydi)."""
    from .telegram import truncate_html

    lines = [f"<b>{_esc(title)}: {_esc(inquiry.number)}</b>"]
    lines.append(_("Channel: %(channel)s") % {"channel": _esc(inquiry.get_channel_display())})
    if inquiry.vehicle_label:
        lines.append(_("Vehicle: %(vehicle)s") % {"vehicle": _esc(inquiry.vehicle_label)})
    if inquiry.vehicle_note:
        lines.append(f"“{_esc(inquiry.vehicle_note)}”")
    if inquiry.vin:
        lines.append(f"VIN: <code>{_esc(inquiry.vin)}</code>")
    if inquiry.registration_photo:
        lines.append(_("Registration photo attached"))
    lines.append(_("Parts:"))
    for index, item in enumerate(inquiry.items.all(), 1):
        line = f"{index}. {_esc(_short(item.name, ITEM_NAME_LIMIT))} × {item.quantity}"
        if item.part_number:
            line += f" — <code>{_esc(item.part_number)}</code>"
        lines.append(line)
    customer = inquiry.customer
    contact = ", ".join(_esc(x) for x in (customer.name, customer.phone, customer.instagram_username) if x)
    lines.append(_("Customer: %(customer)s") % {"customer": contact})
    if customer.is_workshop:
        lines.append(_("Workshop: %(name)s") % {"name": _esc(customer.workshop_name)})
    if inquiry.region:
        lines.append(_("Region: %(region)s") % {"region": _esc(inquiry.region.name)})
    lines.append(_("Preferred contact: %(method)s") % {"method": _esc(inquiry.get_contact_method_display())})
    if inquiry.customer_comment:
        lines.append(_("Comment: %(text)s") % {"text": _esc(_short(inquiry.customer_comment, COMMENT_LIMIT))})
    return truncate_html("\n".join(lines))


def inquiry_manager_buttons(inquiry):
    return [
        [
            {"text": _("🔎 Reviewing"), "callback_data": f"inq:{inquiry.pk}:in_review"},
            {"text": _("❓ Need info"), "callback_data": f"inq:{inquiry.pk}:needs_info"},
        ],
        [
            {"text": _("✅ Prices sent"), "callback_data": f"inq:{inquiry.pk}:quoted"},
            {"text": _("🚫 Not found"), "callback_data": f"inq:{inquiry.pk}:not_found"},
        ],
        [{"text": _("Open in panel"), "url": _url(inquiry.get_manager_url())}],
    ]


def _send_inquiry_created(inquiry_id):
    from apps.inquiries.models import Inquiry

    inquiry = Inquiry.objects.select_related("customer", "region", "make", "model").get(pk=inquiry_id)
    with translation.override(settings.LANGUAGE_CODE):
        notify_managers(_inquiry_manager_text(inquiry, _("🆕 New request")), inquiry_manager_buttons(inquiry))
    if inquiry.channel in ("site", "telegram"):
        notify_customer(
            inquiry.customer,
            lambda: _("Your request %(number)s has been received. The manager will find the part and send prices.")
            % {"number": inquiry.number},
            lambda: _open_button(_("Request status"), inquiry.get_public_url()),
            extra_chat_id=inquiry.notify_chat_id,
        )


def inquiry_created(inquiry):
    _defer(_send_inquiry_created, inquiry.pk)


def _send_inquiry_status(inquiry_id):
    from apps.inquiries.models import Inquiry

    inquiry = Inquiry.objects.select_related("customer").get(pk=inquiry_id)
    status = inquiry.status

    def link():
        # Havola mijoz tilida bo'lishi uchun translation.override ichida chaqiriladi
        return inquiry.get_public_url()

    if status == Inquiry.Status.QUOTED:
        notify_customer(
            inquiry.customer,
            lambda: _("Prices for request %(number)s are ready. Open the link, choose an option and confirm the order.")
            % {"number": inquiry.number},
            lambda: _open_button(_("View prices"), link()),
            lambda: _("autozapchast.uz: prices for %(number)s are ready: %(url)s")
            % {"number": inquiry.number, "url": _url(link())},
            extra_chat_id=inquiry.notify_chat_id,
        )
    elif status == Inquiry.Status.NEEDS_INFO:
        notify_customer(
            inquiry.customer,
            lambda: _("Request %(number)s: the manager needs more information.") % {"number": inquiry.number}
            + ("\n\n" + _esc(_short(inquiry.clarification_message, COMMENT_LIMIT)) if inquiry.clarification_message else "")
            + "\n\n" + _("Reply to this message or call us."),
            lambda: _open_button(_("Request status"), link()),
            lambda: _("autozapchast.uz: more information is needed for %(number)s: %(url)s")
            % {"number": inquiry.number, "url": _url(link())},
            extra_chat_id=inquiry.notify_chat_id,
        )
    elif status == Inquiry.Status.NOT_FOUND:
        notify_customer(
            inquiry.customer,
            lambda: _("Unfortunately, we could not find the part for request %(number)s.") % {"number": inquiry.number},
            None,
            lambda: _("autozapchast.uz: unfortunately, the part for %(number)s was not found.")
            % {"number": inquiry.number},
            extra_chat_id=inquiry.notify_chat_id,
        )


def inquiry_status_changed(inquiry):
    _defer(_send_inquiry_status, inquiry.pk)


# --- Buyurtmalar -------------------------------------------------------------------


def _send_order_created(order_id):
    from apps.orders.models import Order

    order = Order.objects.select_related("customer").get(pk=order_id)
    with translation.override(settings.LANGUAGE_CODE):
        text = "\n".join(
            [
                f"<b>{_esc(_('🧾 New order'))}: {_esc(order.number)}</b>",
                _("Request: %(number)s") % {"number": _esc(order.inquiry.number if order.inquiry else "—")},
                _("Customer: %(customer)s") % {"customer": _esc(order.customer)},
                _("Goods total: %(amount)s") % {"amount": _som(order.goods_total)},
                _("Shipping from abroad: %(amount)s") % {"amount": _som(order.shipping_total)},
            ]
            + (
                [_("Delivery to the region: %(amount)s") % {"amount": _som(order.delivery_fee)}]
                if order.delivery_fee else []
            )
            + [
                _("Total: %(amount)s") % {"amount": _som(order.total)},
                _("Advance payment: %(percent)s%% — %(amount)s")
                % {"percent": order.advance_percent, "amount": _som(order.advance_amount)},
            ]
            + (
                [_("The customer wants to pay: %(amount)s") % {"amount": _som(order.advance_requested)}]
                if order.advance_requested else []
            )
            + [_("Check the order and confirm it in the panel — the customer can pay only after that.")]
        )
        notify_managers(text, _open_button(_("Open in panel"), order.get_manager_url()))
    notify_customer(
        order.customer,
        lambda: _("Order %(number)s has been created.") % {"number": order.number}
        + "\n" + _("Goods: %(goods)s, shipping from abroad: %(shipping)s, total: %(total)s.")
        % {"goods": _som(order.goods_total), "shipping": _som(order.shipping_total), "total": _som(order.total)}
        + "\n" + _("The manager will check the order and confirm it. After that we will send you the payment amount."),
        lambda: _open_button(_("Order status"), order.get_public_url()),
        lambda: _("autozapchast.uz: order %(number)s created, the manager will confirm it: %(url)s")
        % {"number": order.number, "url": _url(order.get_public_url())},
        extra_chat_id=order.notify_chat_id,
    )


def order_created(order):
    _defer(_send_order_created, order.pk)


def _advance_text(order) -> str:
    text = _("Advance payment: %(amount)s. The part is ordered after the advance payment is received.") % {
        "amount": _som(order.planned_advance)}
    if order.planned_advance > order.advance_amount:
        text += "\n" + _("Minimum: %(amount)s.") % {"amount": _som(order.advance_amount)}
    return text


def _send_payment_terms(order_id, changed=False):
    """Mijozga: buyurtma tasdiqlandi (yoki menejer foizni o'zgartirdi) — to'lanadigan summa va to'lov sahifasi."""
    from apps.orders.models import Order

    order = Order.objects.select_related("customer").get(pk=order_id)

    def text():
        head = (
            _("The advance payment for order %(number)s has changed.") if changed
            else _("Order %(number)s is confirmed. You can pay now.")
        ) % {"number": order.number}
        return head + "\n" + _advance_text(order)

    notify_customer(
        order.customer,
        text,
        lambda: _open_button(_("Go to payment"), order.get_public_url()),
        lambda: _("autozapchast.uz: order %(number)s, advance payment %(amount)s: %(url)s")
        % {"number": order.number, "amount": _som(order.planned_advance), "url": _url(order.get_public_url())},
        extra_chat_id=order.notify_chat_id,
    )


def order_confirmed(order):
    _defer(_send_payment_terms, order.pk)


def advance_changed(order):
    _defer(_send_payment_terms, order.pk, True)


def _order_status_text(order):
    from apps.core.templatetags.zap import humandate
    from apps.orders.models import Order

    lines = [_("Order %(number)s: %(status)s") % {"number": order.number, "status": order.get_status_display()}]
    if order.status == Order.Status.ADVANCE_RECEIVED and order.expected_from:
        lines.append(
            _("Expected arrival: %(from)s – %(to)s.")
            % {"from": humandate(order.expected_from), "to": humandate(order.expected_to)}
        )
    if order.status == Order.Status.SHIPPED_TO_REGION:
        shipment = order.shipments.first()
        if shipment:
            details = ", ".join(
                x for x in (shipment.carrier_name, shipment.carrier_phone, shipment.vehicle_plate) if x
            )
            if details:
                lines.append(_("Sent via: %(details)s") % {"details": details})
    if order.status in (Order.Status.SHIPPED_TO_REGION, Order.Status.READY_FOR_PICKUP) and order.balance_due:
        lines.append(_("Remaining payment: %(amount)s") % {"amount": _som(order.balance_due)})
    if order.status == Order.Status.CANCELLED and hasattr(order, "cancellation"):
        lines.append(_("Amount to be refunded: %(amount)s") % {"amount": _som(order.cancellation.refund_amount)})
    return "\n".join(lines)


def _send_order_status(order_id):
    from apps.orders.models import Order

    order = Order.objects.select_related("customer").get(pk=order_id)
    notify_customer(
        order.customer,
        lambda: _esc(_order_status_text(order)),
        lambda: _open_button(_("Order status"), order.get_public_url()),
        lambda: _("autozapchast.uz: order %(number)s — %(status)s. %(url)s")
        % {"number": order.number, "status": order.get_status_display(), "url": _url(order.get_public_url())},
        extra_chat_id=order.notify_chat_id,
    )


def order_status_changed(order):
    _defer(_send_order_status, order.pk)


# --- Qaytarish -----------------------------------------------------------------------


def _send_return_requested(return_id):
    from apps.orders.models import ReturnRequest

    ret = ReturnRequest.objects.select_related("order_item__order").get(pk=return_id)
    order = ret.order_item.order
    with translation.override(settings.LANGUAGE_CODE):
        text = "\n".join(
            [
                f"<b>{_esc(_('↩️ Return request'))}: {_esc(order.number)}</b>",
                f"{_esc(ret.order_item.name)} × {ret.quantity}",
                _esc(ret.description),
            ]
        )
        notify_managers(text, _open_button(_("Open in panel"), order.get_manager_url()))


def return_requested(ret):
    _defer(_send_return_requested, ret.pk)


def _send_return_decided(return_id):
    from apps.orders.models import ReturnRequest

    ret = ReturnRequest.objects.select_related("order_item__order__customer").get(pk=return_id)
    order = ret.order_item.order
    if ret.status == ReturnRequest.Status.APPROVED:
        builder = lambda: _("Your return for order %(number)s is approved. Amount to be refunded: %(amount)s.") % {  # noqa: E731
            "number": order.number, "amount": _som(ret.refund_amount)}
    else:
        builder = lambda: _("Your return for order %(number)s was rejected.") % {"number": order.number} + (  # noqa: E731
            "\n" + _esc(ret.manager_note) if ret.manager_note else "")
    notify_customer(
        order.customer, builder, lambda: _open_button(_("Order status"), order.get_public_url()),
        extra_chat_id=order.notify_chat_id,
    )


def return_decided(ret):
    _defer(_send_return_decided, ret.pk)


# --- Statik QR orqali to'lov ------------------------------------------------------------


def _send_payment_claim_created(claim_id):
    from django.urls import reverse

    from apps.orders.models import PaymentClaim

    claim = PaymentClaim.objects.select_related("order__customer", "qr").get(pk=claim_id)
    order = claim.order
    with translation.override(settings.LANGUAGE_CODE):
        lines = [
            f"<b>{_esc(_('💳 Payment to confirm'))}: {_esc(order.number)}</b>",
            _("Amount: %(amount)s") % {"amount": _som(claim.amount)},
            _("App: %(app)s") % {"app": _esc(claim.app_label)},
            _("Customer: %(customer)s") % {"customer": _esc(order.customer)},
        ]
        if claim.comment:
            lines.append(_esc(_short(claim.comment, COMMENT_LIMIT)))
        if not claim.receipt:
            lines.append(_("No receipt attached."))
        buttons = [[{"text": _("Open in panel"), "url": _url(order.get_manager_url() + "#payments")}]]
        if claim.receipt:
            receipt_url = reverse("manager:private_file", kwargs={"kind": "receipt", "pk": claim.pk})
            buttons.append([{"text": _("Receipt"), "url": _url(receipt_url)}])
        notify_managers("\n".join(lines), buttons)


def payment_claim_created(claim):
    _defer(_send_payment_claim_created, claim.pk)


def _send_payment_claim_decided(claim_id):
    from apps.orders.models import PaymentClaim

    claim = PaymentClaim.objects.select_related("order__customer", "payment").get(pk=claim_id)
    order = claim.order
    if claim.status == PaymentClaim.Status.CONFIRMED:
        amount = claim.payment.amount if claim.payment else claim.amount

        def text():
            message = _("Payment of %(amount)s for order %(number)s is confirmed. Thank you!") % {
                "amount": _som(amount), "number": order.number}
            if order.is_active and order.balance_due:
                message += "\n" + _("Left to pay: %(amount)s") % {"amount": _som(order.balance_due)}
            return message

        def sms():
            return _("autozapchast.uz: payment of %(amount)s for %(number)s is confirmed.") % {
                "amount": _som(amount), "number": order.number}
    elif claim.status == PaymentClaim.Status.REJECTED:
        def text():
            return _("The payment of %(amount)s for order %(number)s was not confirmed.") % {
                "amount": _som(claim.amount), "number": order.number} + (
                "\n" + _esc(_short(claim.reject_reason, COMMENT_LIMIT)) if claim.reject_reason else "")

        def sms():
            return _("autozapchast.uz: the payment for %(number)s was not confirmed. Details: %(url)s") % {
                "number": order.number, "url": _url(order.get_public_url())}
    else:
        return
    notify_customer(
        order.customer, text, lambda: _open_button(_("Order status"), order.get_public_url()), sms,
        extra_chat_id=order.notify_chat_id,
    )


def payment_claim_confirmed(claim):
    _defer(_send_payment_claim_decided, claim.pk)


def payment_claim_rejected(claim):
    _defer(_send_payment_claim_decided, claim.pk)
