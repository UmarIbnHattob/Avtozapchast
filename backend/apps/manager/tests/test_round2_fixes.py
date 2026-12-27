"""QA 2-tur tuzatishlari (menejer paneli): viloyatga yetkazish narxi, oldindan to'lov qotirilgani,
kutilayotgan "To'ladim" xabari bilan bekor qilish, qism sonini o'zgartirish (olib kelish narxi, qayta yuborish)."""

import pytest


def _msg_variants(msgid):
    """Xabar har qanday interfeys tilida (en, uz, uz-cyrl, ru) bo'lishi mumkin."""
    from django.utils import translation

    out = []
    for lang in ("en", "uz", "uz-cyrl", "ru"):
        with translation.override(lang):
            out.append(translation.gettext(msgid))
    return out


def _has_msg(texts, msgid):
    return any(v in t for t in texts for v in _msg_variants(msgid))
from django.contrib.messages import get_messages
from django.urls import reverse

from apps.core.models import BusinessSettings
from apps.inquiries.models import Inquiry, Quote
from apps.orders import payments
from apps.orders import services as order_services
from apps.orders.models import Order, Payment
from conftest import add_quote, make_png

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff_client(client, manager_user):
    client.force_login(manager_user)
    return client


def _order(quoted_inquiry):
    quotes = list(Quote.objects.filter(item__inquiry=quoted_inquiry).order_by("id"))
    return order_services.confirm_order(order_services.create_order_from_quotes(quoted_inquiry, [quotes[0], quotes[2]]))


def _texts(response):
    return [str(m) for m in get_messages(response.wsgi_request)]


# --- 2 / 3. Viloyatga yetkazish narxi ---------------------------------------------------------------


def test_delivery_fee_editable_after_qr_advance_confirmed(staff_client, quoted_inquiry, manager_user):
    """QA: oldindan to'lov QR orqali tasdiqlangach ham yetkazish narxi kiritiladi; jami va qarz yangilanadi."""
    order = _order(quoted_inquiry)
    claim = payments.create_payment_claim(order, order.advance_amount, receipt=make_png())
    payments.confirm_payment_claim(claim, manager_user)
    payments.confirm_advance_if_covered(order, manager_user)
    order.refresh_from_db()
    assert order.status == Order.Status.ADVANCE_RECEIVED
    advance = (order.advance_percent, order.advance_amount)
    url = reverse("manager:order_delivery_fee", kwargs={"pk": order.pk})
    response = staff_client.post(url, {"delivery_fee": "150 000"})
    order.refresh_from_db()
    assert order.delivery_fee == 150_000
    assert order.total == order.goods_total + order.shipping_total + 150_000
    assert order.balance_due == order.total - order.amount_paid
    assert (order.advance_percent, order.advance_amount) == advance
    assert not any("recalculated" in text for text in _texts(response))


def test_delivery_fee_does_not_apply_new_settings_to_existing_order(staff_client, quoted_inquiry):
    """QA test_advance_changes_on_fee_with_setting_change: oldindan to'lov 30% qoladi."""
    order = _order(quoted_inquiry)
    assert (order.advance_percent, order.advance_amount) == (30, 3_060_000)
    biz = BusinessSettings.get()
    biz.advance_percent_low = 40
    biz.save()
    staff_client.post(reverse("manager:order_delivery_fee", kwargs={"pk": order.pk}), {"delivery_fee": "150000"})
    order.refresh_from_db()
    assert order.delivery_fee == 150_000
    assert (order.advance_percent, order.advance_amount) == (30, 3_060_000)


def test_delivery_fee_shows_advance_change_message(staff_client, quoted_inquiry):
    biz = BusinessSettings.get()
    biz.threshold_includes_delivery = True
    biz.advance_threshold = 10_300_000
    biz.save()
    order = _order(quoted_inquiry)
    response = staff_client.post(
        reverse("manager:order_delivery_fee", kwargs={"pk": order.pk}), {"delivery_fee": "200000"}
    )
    order.refresh_from_db()
    assert order.advance_percent == 50
    assert any("50%" in text for text in _texts(response))


def test_delivery_fee_rejected_on_completed_order(staff_client, quoted_inquiry, manager_user):
    order = _order(quoted_inquiry)
    order_services.record_payment(order, Payment.Kind.ADVANCE, order.total, Payment.Method.CASH)
    order_services.confirm_advance(order, manager_user)
    for status in (Order.Status.ORDERED_ABROAD, Order.Status.ARRIVED, Order.Status.READY_FOR_PICKUP,
                   Order.Status.COMPLETED):
        order_services.change_status(order, status, manager_user)
    staff_client.post(reverse("manager:order_delivery_fee", kwargs={"pk": order.pk}), {"delivery_fee": "150000"})
    order.refresh_from_db()
    assert order.delivery_fee == 0


# --- 4. Kutilayotgan "To'ladim" xabari bilan bekor qilish -------------------------------------------


def test_cancel_view_blocked_with_pending_claim(staff_client, quoted_inquiry):
    order = _order(quoted_inquiry)
    payments.create_payment_claim(order, order.advance_amount, receipt=make_png())
    preview = staff_client.post(
        reverse("manager:order_cancel_preview", kwargs={"pk": order.pk}),
        {"reason": "voz kechdi", "travel_costs": "0", "initiated_by_customer": "on"},
    )
    assert preview.context["calc"].pending_claims == 1
    response = staff_client.post(
        reverse("manager:order_cancel", kwargs={"pk": order.pk}),
        {"reason": "voz kechdi", "travel_costs": "0", "initiated_by_customer": "on"},
    )
    order.refresh_from_db()
    assert order.status == Order.Status.AWAITING_ADVANCE
    assert _has_msg(
        _texts(response),
        "The customer has reported a payment that is waiting for confirmation. "
        "Confirm or reject pending payments first.",
    )


# --- 8. Qism sonini o'zgartirish -------------------------------------------------------------------


def _quantity_url(item):
    return reverse("manager:item_quantity", kwargs={"pk": item.pk})


def test_quantity_change_scales_line_shipping(staff_client, inquiry):
    item = inquiry.items.get(part_number="48510-60320")  # 2 dona
    quote = add_quote(item, 1_000_000, shipping_price=200_000, shipping_cost=150_000)
    response = staff_client.post(_quantity_url(item), {"quantity": "3"})
    item.refresh_from_db()
    quote.refresh_from_db()
    assert item.quantity == 3
    assert (quote.shipping_price, quote.shipping_cost) == (300_000, 225_000)
    assert quote.customer_total == 3 * 1_000_000 + 300_000
    assert _has_msg(
        _texts(response),
        "The shipping prices of the options were recalculated for the new quantity. Check the options.",
    )


def test_quantity_change_rounds_shipping_price_up(staff_client, inquiry):
    item = inquiry.items.get(part_number="48510-60320")
    quote = add_quote(item, 1_000_000, shipping_price=100_500, shipping_cost=100_001)
    staff_client.post(_quantity_url(item), {"quantity": "3"})
    quote.refresh_from_db()
    assert BusinessSettings.get().price_rounding == 1000
    assert quote.shipping_price == 151_000  # 100 500 × 3 / 2 = 150 750 → 1000 so'mga yuqoriga
    assert quote.shipping_cost == 150_002  # 100 001 × 3 / 2 = 150 001,5 → yuqoriga


def test_quantity_change_after_prices_sent_requires_resend(staff_client, quoted_inquiry, monkeypatch):
    """QA test_qty_change_stale_shipping: narxlar yuborilgan — son faqat qayta yuborish belgisi bilan o'zgaradi."""
    from apps.notifications import services as notify

    sent = []
    monkeypatch.setattr(notify, "inquiry_status_changed", lambda inquiry: sent.append(inquiry.pk))
    item = quoted_inquiry.items.get(part_number="48510-60320")
    quote = add_quote(item, 1_000_000, shipping_price=200_000, number="48510-60321")
    response = staff_client.post(_quantity_url(item), {"quantity": "10"})
    item.refresh_from_db()
    quote.refresh_from_db()
    assert item.quantity == 2 and quote.shipping_price == 200_000
    assert _has_msg(
        _texts(response),
        "Prices have already been sent to the customer. To change the quantity, tick "
        "“Send the updated prices to the customer again”.",
    )
    assert sent == []
    response = staff_client.post(_quantity_url(item), {"quantity": "10", "confirm_resend": "on"})
    item.refresh_from_db()
    quote.refresh_from_db()
    assert item.quantity == 10
    assert quote.shipping_price == 1_000_000
    assert quote.customer_total == 10 * 1_000_000 + 1_000_000
    assert sent == [quoted_inquiry.pk]
    quoted_inquiry.refresh_from_db()
    assert quoted_inquiry.status == Inquiry.Status.QUOTED


def test_quantity_change_rolled_back_when_resend_fails(staff_client, quoted_inquiry):
    import datetime as dt

    from django.utils import timezone

    item = quoted_inquiry.items.get(part_number="48510-60320")
    Quote.objects.filter(item__inquiry=quoted_inquiry).update(
        valid_until=timezone.localdate() - dt.timedelta(days=1)
    )
    staff_client.post(_quantity_url(item), {"quantity": "5", "confirm_resend": "on"})
    item.refresh_from_db()
    assert item.quantity == 2


def test_quantity_change_blocked_for_accepted_request(staff_client, quoted_inquiry):
    _order(quoted_inquiry)
    item = quoted_inquiry.items.get(part_number="48510-60320")
    staff_client.post(_quantity_url(item), {"quantity": "5", "confirm_resend": "on"})
    item.refresh_from_db()
    assert item.quantity == 2
