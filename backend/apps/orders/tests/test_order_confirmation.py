"""Menejer tasdig'i, oldindan to'lov foizi va mijozning "Boshqa summa" si (egasi talabi, 2026-12-27)."""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.inquiries.models import Quote
from apps.orders import payments, services
from apps.orders.models import Order, Payment, PaymentClaim

pytestmark = pytest.mark.django_db

# quoted_inquiry: tovar 10 200 000 so'm, 30% = 3 060 000
MINIMUM, GOODS = 3_060_000, 10_200_000


@pytest.fixture
def quotes(quoted_inquiry):
    found = list(Quote.objects.filter(item__inquiry=quoted_inquiry).order_by("id"))
    return [found[0], found[2]]


@pytest.fixture
def new_order(quoted_inquiry, quotes):
    return services.create_order_from_quotes(quoted_inquiry, quotes)


def _choose(quotes, region, **extra):
    data = {f"item_{q.item_id}": q.pk for q in quotes}
    return {**data, "delivery_method": "taxi", "region": region.pk, "city": "Yunusobod", "consent": "on", **extra}


# --- Tasdiq bosqichi ---------------------------------------------------------------------


def test_new_order_waits_for_manager_and_asks_no_payment(client, new_order, manager_user):
    assert new_order.status == Order.Status.AWAITING_CONFIRMATION
    assert payments.payment_due(new_order) is None
    html = client.get(new_order.get_public_url() + "?new=1").content.decode()
    assert 'id="pay-form"' not in html and "Menejer buyurtmangizni tekshirmoqda" in html
    # Tasdiqdan oldin to'lov yozilmaydi va holatni boshqa yo'l bilan o'tkazib bo'lmaydi
    with pytest.raises(ValidationError):
        services.record_payment(new_order, Payment.Kind.ADVANCE, MINIMUM, Payment.Method.CASH, manager_user)
    with pytest.raises(ValidationError):
        services.confirm_advance(new_order, manager_user, allow_partial=True)
    for status in (Order.Status.AWAITING_ADVANCE, Order.Status.ORDERED_ABROAD):
        with pytest.raises(ValidationError):
            services.change_status(new_order, status, manager_user)
    with pytest.raises(ValidationError):
        payments.create_payment_claim(new_order, MINIMUM)


def test_timeline_shows_confirmation_step_only_when_it_happened(new_order):
    assert new_order.timeline()[0]["status"] == Order.Status.AWAITING_CONFIRMATION
    order = services.confirm_order(new_order)
    assert [s["status"] for s in order.timeline()][:2] == [
        Order.Status.AWAITING_CONFIRMATION, Order.Status.AWAITING_ADVANCE]
    order.status_logs.filter(status=Order.Status.AWAITING_CONFIRMATION).delete()  # eski buyurtma
    assert order.timeline()[0]["status"] == Order.Status.AWAITING_ADVANCE


@pytest.mark.parametrize("percent, amount", [(30, MINIMUM), (50, 5_100_000), (100, GOODS), (1, 102_000)])
def test_manager_confirms_with_percent(client, new_order, manager_user, percent, amount):
    client.force_login(manager_user)
    url = reverse("manager:order_confirm", args=[new_order.pk])
    assert client.post(url, {"percent": percent}).status_code == 302
    new_order.refresh_from_db()
    assert new_order.status == Order.Status.AWAITING_ADVANCE
    assert (new_order.advance_percent, new_order.advance_amount) == (percent, amount)
    assert payments.payment_due(new_order).to_pay == amount
    assert new_order.status_logs.filter(status="awaiting_advance", changed_by=manager_user).exists()
    # Ikkinchi marta tasdiqlash hech narsani o'zgartirmaydi
    client.post(url, {"percent": 70})
    new_order.refresh_from_db()
    assert new_order.advance_percent == percent


@pytest.mark.parametrize("percent", ["0", "101", "", "abc", "-5"])
def test_wrong_percent_rejected(client, new_order, manager_user, percent):
    client.force_login(manager_user)
    client.post(reverse("manager:order_confirm", args=[new_order.pk]), {"percent": percent})
    new_order.refresh_from_db()
    assert new_order.status == Order.Status.AWAITING_CONFIRMATION and new_order.advance_percent == 30


def test_confirm_requires_staff(client, new_order):
    client.post(reverse("manager:order_confirm", args=[new_order.pk]), {"percent": 100})
    new_order.refresh_from_db()
    assert new_order.status == Order.Status.AWAITING_CONFIRMATION


def test_percent_survives_delivery_fee_recalculation(new_order):
    new_order.advance_rules = {**new_order.advance_rules, "threshold_includes_delivery": True}
    new_order.save()
    order = services.confirm_order(new_order, percent=100)
    order, changed = services.set_delivery_fee(order, 60_000_000)
    assert not changed and (order.advance_percent, order.advance_amount) == (100, GOODS)


def test_percent_can_be_fixed_until_customer_pays(client, new_order, manager_user):
    client.force_login(manager_user)
    order = services.confirm_order(new_order)
    url = reverse("manager:order_advance_percent", args=[order.pk])
    client.post(url, {"percent": 50})
    order.refresh_from_db()
    assert order.advance_amount == 5_100_000
    claim = payments.create_payment_claim(order, 5_100_000, receipt="x.jpg")
    client.post(url, {"percent": 100})
    order.refresh_from_db()
    assert order.advance_percent == 50  # mijoz to'lov yubordi — endi o'zgarmaydi
    assert claim.status == PaymentClaim.Status.PENDING


def test_manager_pages_show_confirmation(client, new_order, manager_user):
    client.force_login(manager_user)
    html = client.get(reverse("manager:order", args=[new_order.pk])).content.decode()
    assert reverse("manager:order_confirm", args=[new_order.pk]) in html
    assert reverse("manager:order_payment", args=[new_order.pk]) not in html
    assert reverse("manager:order_transition", args=[new_order.pk]) not in html
    assert reverse("manager:order_cancel", args=[new_order.pk]) in html
    assert new_order.number in client.get(reverse("manager:order_list") + "?status=to_confirm").content.decode()
    assert "?status=to_confirm" in client.get(reverse("manager:dashboard")).content.decode()


def test_unconfirmed_order_can_be_cancelled_free(new_order, manager_user):
    calc = services.calculate_cancellation(new_order, travel_costs=0)
    assert (calc.commission_amount, calc.refund_amount) == (0, 0)
    assert Order.Status.AWAITING_CONFIRMATION in Order.CANCELLABLE


# --- Mijozning "Boshqa summa" si ------------------------------------------------------------


def test_customer_chooses_larger_amount(client, quoted_inquiry, quotes, region):
    response = client.post(quoted_inquiry.get_public_url(), _choose(quotes, region, advance_amount="5 000 000"))
    assert response.status_code == 302
    order = Order.objects.get()
    # Majburiy summa o'zgarmaydi, tanlangani alohida saqlanadi
    assert (order.advance_amount, order.advance_requested) == (MINIMUM, 5_000_000)
    order = services.confirm_order(order)
    due = payments.payment_due(order)
    assert (due.to_pay, due.minimum) == (5_000_000, MINIMUM)


@pytest.mark.parametrize("raw, stored", [("", 0), ("3060000", 0), ("3 060 001", 3_060_001)])
def test_customer_amount_minimum_is_allowed(client, quoted_inquiry, quotes, region, raw, stored):
    client.post(quoted_inquiry.get_public_url(), _choose(quotes, region, advance_amount=raw))
    assert Order.objects.get().advance_requested == stored


@pytest.mark.parametrize("raw", ["3059999", "0", "-5000000", "99 999 999 999", "abc", "5.5"])
def test_customer_amount_outside_limits_rejected(client, quoted_inquiry, quotes, region, raw):
    response = client.post(quoted_inquiry.get_public_url(), _choose(quotes, region, advance_amount=raw))
    assert response.status_code == 400 and not Order.objects.exists()
    assert f'value="{raw}"' in response.content.decode()  # yozgani yo'qolmaydi


def test_manager_percent_above_customer_choice_wins(quoted_inquiry, quotes):
    order = services.create_order_from_quotes(quoted_inquiry, quotes, advance=5_000_000)
    order = services.confirm_order(order, percent=100)
    assert payments.payment_due(order).to_pay == GOODS


def test_minimum_is_enough_even_if_customer_planned_more(quoted_inquiry, quotes, manager_user):
    order = services.confirm_order(services.create_order_from_quotes(quoted_inquiry, quotes, advance=5_000_000))
    claim = payments.create_payment_claim(order, MINIMUM, receipt="x.jpg")
    assert payments.payment_due(order).to_pay == 0  # eng kam summa yuborildi — ortiqchasi so'ralmaydi
    payments.confirm_payment_claim(claim, manager_user)
    order.refresh_from_db()
    assert payments.payment_due(order) is None
    assert services.confirm_advance(order, manager_user).status == Order.Status.ADVANCE_RECEIVED


def test_customer_changes_amount_on_payment_page(client, new_order):
    order = services.confirm_order(new_order)
    url = reverse("orders:advance_amount", args=[order.token])
    assert 'name="advance_amount"' in client.get(order.get_public_url()).content.decode()
    client.post(url, {"advance_amount": "4 000 000"})
    order.refresh_from_db()
    assert payments.payment_due(order).to_pay == 4_000_000
    assert f'data-copy-text="{4_000_000}"' in client.get(order.get_public_url()).content.decode()
    client.post(url, {"advance_amount": "1000"})  # kam summa qabul qilinmaydi
    order.refresh_from_db()
    assert order.advance_requested == 4_000_000
    client.post(url, {"advance_amount": ""})  # bo'sh — eng kam summaga qaytadi
    order.refresh_from_db()
    assert payments.payment_due(order).to_pay == MINIMUM
    payments.create_payment_claim(order, MINIMUM, receipt="x.jpg")
    client.post(url, {"advance_amount": "5000000"})  # to'lov yuborilgach o'zgarmaydi
    order.refresh_from_db()
    assert order.advance_requested == 0


def test_amount_cannot_be_set_before_confirmation(client, new_order):
    client.post(reverse("orders:advance_amount", args=[new_order.token]), {"advance_amount": "5000000"})
    new_order.refresh_from_db()
    assert new_order.advance_requested == 0
