"""Dizayn 3-bosqich (menejer paneli): ko'rinishga oid kontekst va shablon shartlari."""

import datetime as dt
import re

def _in_html(msgid, html):
    """Matn har qanday interfeys tilida (en, uz, uz-cyrl, ru) bo'lishi mumkin."""
    from django.utils import translation
    from django.utils.html import escape

    for lang in ("en", "uz", "uz-cyrl", "ru"):
        with translation.override(lang):
            text = translation.gettext(msgid)
        if text in html or escape(text) in html:
            return True
    return False


import pytest
from django.urls import reverse
from django.utils import timezone

from apps.core.models import BusinessSettings, Holiday
from apps.inquiries.models import Channel, Inquiry, Quote
from apps.inquiries.services import create_inquiry
from apps.orders import services as order_services
from apps.orders.models import Order, Payment, PaymentClaim


@pytest.fixture
def staff_client(client, manager_user):
    client.force_login(manager_user)
    return client


def _order(quoted_inquiry):
    quotes = list(Quote.objects.filter(item__inquiry=quoted_inquiry).order_by("id"))
    return order_services.confirm_order(order_services.create_order_from_quotes(quoted_inquiry, [quotes[0], quotes[2]]))


def _paid_order(quoted_inquiry, user):
    order = _order(quoted_inquiry)
    order_services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH, user)
    order_services.confirm_advance(order, user)
    order.refresh_from_db()
    return order


# --- So'rov: sonni o'zgartirishda "narxlarni qayta yuborish" belgisi --------------------------------


def _quantity_form(html, item):
    action = reverse("manager:item_quantity", kwargs={"pk": item.pk})
    match = re.search(rf'<form method="post" action="{re.escape(action)}".*?</form>', html, re.S)
    assert match, "son shakli topilmadi"
    return match.group(0)


def test_confirm_resend_shown_when_quoted_and_item_has_options(staff_client, quoted_inquiry):
    item = quoted_inquiry.items.first()
    assert quoted_inquiry.status == Inquiry.Status.QUOTED and item.quotes.exists()
    html = staff_client.get(reverse("manager:inquiry", kwargs={"pk": quoted_inquiry.pk})).content.decode()
    assert 'name="confirm_resend"' in _quantity_form(html, item)


def test_confirm_resend_hidden_before_prices_sent(staff_client, quoted_inquiry):
    quoted_inquiry.set_status(Inquiry.Status.IN_REVIEW)
    item = quoted_inquiry.items.first()
    html = staff_client.get(reverse("manager:inquiry", kwargs={"pk": quoted_inquiry.pk})).content.decode()
    assert 'name="confirm_resend"' not in _quantity_form(html, item)


def test_confirm_resend_hidden_for_item_without_options(staff_client, inquiry):
    inquiry.set_status(Inquiry.Status.QUOTED)
    item = inquiry.items.first()
    item.quotes.all().delete()
    html = staff_client.get(reverse("manager:inquiry", kwargs={"pk": inquiry.pk})).content.decode()
    assert 'name="confirm_resend"' not in _quantity_form(html, item)


def test_confirm_resend_checkbox_changes_quantity(staff_client, quoted_inquiry):
    item = quoted_inquiry.items.first()
    url = reverse("manager:item_quantity", kwargs={"pk": item.pk})
    old = item.quantity
    staff_client.post(url, {"quantity": str(old + 1), "confirm_resend": "on"})
    item.refresh_from_db()
    assert item.quantity == old + 1


# --- Buyurtma: viloyatga yetkazish narxi shakli faol buyurtmada ------------------------------------


def test_delivery_fee_form_shown_for_active_order_after_advance(staff_client, quoted_inquiry, manager_user):
    order = _paid_order(quoted_inquiry, manager_user)
    assert order.status != Order.Status.AWAITING_ADVANCE and order.is_active
    html = staff_client.get(reverse("manager:order", kwargs={"pk": order.pk})).content.decode()
    assert reverse("manager:order_delivery_fee", kwargs={"pk": order.pk}) in html
    assert _in_html("The advance payment does not change.", html)


def test_delivery_fee_form_hidden_for_closed_order(staff_client, quoted_inquiry, manager_user):
    order = _paid_order(quoted_inquiry, manager_user)
    order_services.cancel_order(order, "test", 0, user=manager_user)
    html = staff_client.get(reverse("manager:order", kwargs={"pk": order.pk})).content.decode()
    assert reverse("manager:order_delivery_fee", kwargs={"pk": order.pk}) not in html


# --- Bekor qilish: tasdiq kutayotgan to'lov bo'lsa tugma o'chiq -----------------------------------


def _cancel_button(html):
    match = re.search(r'<form method="post" action="[^"]*/bekor/".*?</form>', html, re.S)
    assert match, "bekor qilish shakli topilmadi"
    return re.search(r"<button[^>]*>", match.group(0)).group(0)


def test_cancel_button_disabled_with_pending_claims(staff_client, quoted_inquiry):
    order = _order(quoted_inquiry)
    PaymentClaim.objects.create(order=order, amount=100_000, method=Payment.Method.CLICK)
    response = staff_client.get(reverse("manager:order", kwargs={"pk": order.pk}))
    assert response.context["pending_claims"] == 1
    html = response.content.decode()
    assert "disabled" in _cancel_button(html)
    assert _in_html("Confirm or reject pending payments first.", html)
    preview = staff_client.post(reverse("manager:order_cancel_preview", kwargs={"pk": order.pk}), {"travel_costs": "0"})
    assert _in_html("Confirm or reject pending payments first.", preview.content.decode())


def test_cancel_button_enabled_without_pending_claims(staff_client, quoted_inquiry):
    order = _order(quoted_inquiry)
    PaymentClaim.objects.create(order=order, amount=100_000, method=Payment.Method.CLICK,
                                status=PaymentClaim.Status.REJECTED)
    response = staff_client.get(reverse("manager:order", kwargs={"pk": order.pk}))
    assert response.context["pending_claims"] == 0
    assert "disabled" not in _cancel_button(response.content.decode())


# --- Bosh sahifa diagrammalari --------------------------------------------------------------------


def test_dashboard_week_chart(staff_client, customer):
    today = timezone.localdate()
    for _ in range(3):
        create_inquiry(customer, [{"name": "Fara"}], channel=Channel.TELEGRAM, notify=False)
    old = create_inquiry(customer, [{"name": "Oyna"}], channel=Channel.SITE, notify=False)
    Inquiry.objects.filter(pk=old.pk).update(created_at=timezone.now() - dt.timedelta(days=2))
    ancient = create_inquiry(customer, [{"name": "Eski"}], channel=Channel.SITE, notify=False)
    Inquiry.objects.filter(pk=ancient.pk).update(created_at=timezone.now() - dt.timedelta(days=40))
    Holiday.objects.create(date=today - dt.timedelta(days=1), name="Bayram")

    week = staff_client.get(reverse("manager:dashboard")).context["week_chart"]
    rows = week["rows"]
    assert [row["date"] for row in rows] == [today - dt.timedelta(days=n) for n in range(6, -1, -1)]
    assert rows[-1]["today"] and rows[-1]["count"] == 3 and rows[-1]["ratio"] == "1.000"
    assert rows[-3]["count"] == 1 and rows[-3]["ratio"] == "0.333"
    assert week["total"] == 4  # 40 kun oldingisi kirmaydi
    assert rows[-2]["off"]  # bayram
    saturday = BusinessSettings.get().saturday_is_workday
    for row in rows:
        if row["date"].weekday() == 6:
            assert row["off"]
        if row["date"].weekday() == 5:
            assert row["off"] is (not saturday)


def test_dashboard_channel_chart(staff_client, customer):
    for channel in (Channel.TELEGRAM, Channel.TELEGRAM, Channel.PHONE):
        create_inquiry(customer, [{"name": "Fara"}], channel=channel, notify=False)
    old = create_inquiry(customer, [{"name": "Eski"}], channel=Channel.INSTAGRAM, notify=False)
    Inquiry.objects.filter(pk=old.pk).update(created_at=timezone.now() - dt.timedelta(days=31))
    response = staff_client.get(reverse("manager:dashboard"))
    chart = response.context["channel_chart"]
    rows = {row["value"]: row for row in chart["rows"]}
    assert list(rows) == list(Channel.values)
    assert rows["telegram"]["count"] == 2 and rows["telegram"]["ratio"] == "1.000"
    assert rows["phone"]["ratio"] == "0.500"
    assert rows["instagram"]["count"] == 0 and rows["site"]["count"] == 0
    assert chart["total"] == 3
    html = response.content.decode()
    # Diagrammaning matnli muqobili (role="img" + aria-label) va CSS qiymati lokalizatsiyasiz
    assert 'class="chart-bars" role="img"' in html and "--v: 0.500" in html


def test_dashboard_chart_values_not_localized(client, manager_user, customer):
    client.force_login(manager_user)
    create_inquiry(customer, [{"name": "Fara"}], channel=Channel.PHONE, notify=False)
    create_inquiry(customer, [{"name": "Oyna"}], channel=Channel.SITE, notify=False)
    create_inquiry(customer, [{"name": "Oyna"}], channel=Channel.SITE, notify=False)
    response = client.get("/ru" + reverse("manager:dashboard"))
    html = response.content.decode()
    assert 'lang="ru"' in html and "--v: 0.500" in html and "--v: 0,5" not in html


# --- Planshet: so'rov sahifasi yonidagi ro'yxat ---------------------------------------------------


def test_inquiry_sidebar_follows_last_list_filter(staff_client, inquiry, customer):
    other = create_inquiry(customer, [{"name": "Oyna"}], channel=Channel.PHONE, notify=False)
    staff_client.get(reverse("manager:inquiry_list"), {"channel": "phone"})
    response = staff_client.get(reverse("manager:inquiry", kwargs={"pk": inquiry.pk}))
    sidebar = response.context["sidebar"]
    assert sidebar["querystring"] == "channel=phone"
    assert [i.pk for i in sidebar["items"]] == [other.pk]
