"""Omborda bor / buyurtma asosida: ikkala holat ham ishlaydi (egasi talabi, 2026-12-28)."""

import datetime as dt

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Brand, Part
from apps.core.models import BusinessSettings
from apps.inquiries.models import Quote
from apps.orders import services
from apps.orders.models import Order, Payment

pytestmark = pytest.mark.django_db
S = Order.Status


@pytest.fixture
def parts(db):
    brand = Brand.objects.create(name="KYB", is_original=False)
    return [
        Part.objects.create(brand=brand, number=number, name=name, name_uz=name, show_in_catalog=True, in_stock=stock)
        for number, name, stock in (("339-024", "Ombor amortizatori", True), ("551100", "Zakaz amortizatori", False))
    ]


@pytest.fixture
def stock_inquiry(inquiry, usd_rate, parts, manager_user):
    """So'rovdagi hamma qism ombordagi raqam bilan."""
    inquiry.items.update(part_number="339024")
    return inquiry


def _quote_data(item, **extra):
    data = {"kind": "analog", "brand_name": "KYB", "part_number": "339024", "cost": "40", "currency": "USD",
            "markup_percent": "20", "shipping_method": "stock", "lead_time_min": "1", "lead_time_max": "3",
            "valid_until": (timezone.localdate() + dt.timedelta(days=5)).isoformat(), **extra}
    return {f"q{item.pk}-{k}": v for k, v in data.items()}


def test_default_is_to_order():
    assert Part(number="1").in_stock is False


def test_catalog_badge_filter_and_part_page(client, parts):
    url = reverse("catalog:list")
    html = client.get(url).content.decode()
    assert html.count("part-card-stock") == 1 and "stock=1" in html
    only = client.get(url, {"stock": "1", "q": "amortizatori"})
    assert [p.pk for p in only.context["parts"]] == [parts[0].pk]
    assert "stock" not in only.context["stock_url"] and "q=" in only.context["stock_url"]
    in_stock = client.get(parts[0].get_absolute_url()).content.decode()
    to_order = client.get(parts[1].get_absolute_url()).content.decode()
    assert "Omborda bor — 1–3 ish kunida tayyor" in in_stock and "5–21 ish kuni" not in in_stock.split("<footer")[0].split("<main")[1]
    assert "Omborda bor" not in to_order and "5–21 ish kuni" in to_order


def test_no_stock_filter_when_nothing_in_stock(client, parts):
    Part.objects.update(in_stock=False)
    assert "stock-filter" not in client.get(reverse("catalog:list")).content.decode()


def test_quote_form_is_prefilled_for_stock_part(client, stock_inquiry, manager_user):
    client.force_login(manager_user)
    response = client.get(reverse("manager:inquiry", args=[stock_inquiry.pk]))
    item = response.context["items"][0]
    assert item.stock_part.number == "339-024"
    initial = item.quote_form.initial
    assert (initial["shipping_method"], initial["lead_time_min"], initial["lead_time_max"]) == ("stock", 1, 3)
    assert "Omborda bor: Ombor amortizatori" in response.content.decode()


def test_stock_quote_never_charges_shipping(client, stock_inquiry, manager_user):
    client.force_login(manager_user)
    item = stock_inquiry.items.first()
    data = _quote_data(item, shipping_cost="500000", shipping_price="700000", weight_kg="5")
    assert client.post(reverse("manager:quote_add", args=[item.pk]), data).status_code == 302
    quote = Quote.objects.get(item=item)
    assert (quote.shipping_method, quote.shipping_cost, quote.shipping_price) == ("stock", 0, 0)


def _order(inquiry, methods):
    today = timezone.localdate()
    quotes = [
        Quote.objects.create(
            item=item, sale_price=600_000, cost=40, rate=12_000, shipping_method=method,
            shipping_price=0 if method == "stock" else 200_000, valid_until=today + dt.timedelta(days=5),
            lead_time_min=1 if method == "stock" else 5, lead_time_max=3 if method == "stock" else 21)
        for item, method in zip(inquiry.items.all(), methods)
    ]
    inquiry.set_status(inquiry.Status.QUOTED)
    order = services.confirm_order(services.create_order_from_quotes(inquiry, quotes))
    services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH)
    return services.confirm_advance(order)


def test_stock_order_skips_abroad_stages(client, stock_inquiry, manager_user):
    count = stock_inquiry.items.count()
    order = _order(stock_inquiry, ["stock"] * count)
    assert order.is_from_stock and order.shipping_total == 0
    assert order.allowed_transitions() == [S.SHIPPED_TO_REGION, S.READY_FOR_PICKUP]
    steps = [s["status"] for s in order.timeline()]
    assert not {S.ORDERED_ABROAD, S.IN_TRANSIT, S.ARRIVED} & set(steps) and S.SHIPPED_TO_REGION in steps
    assert (order.expected_to - order.advance_paid_at).days < 14
    client.force_login(manager_user)
    html = client.get(reverse("manager:order", args=[order.pk])).content.decode()
    assert 'id="shipment"' in html
    assert services.change_status(order, S.SHIPPED_TO_REGION, manager_user).status == S.SHIPPED_TO_REGION


def test_mixed_order_keeps_abroad_stages(stock_inquiry):
    count = stock_inquiry.items.count()
    assert count > 1
    order = _order(stock_inquiry, ["stock"] + ["air"] * (count - 1))
    assert not order.is_from_stock
    assert order.allowed_transitions() == [S.ORDERED_ABROAD]
    assert S.ORDERED_ABROAD in [s["status"] for s in order.timeline()]


def test_stock_days_are_a_setting(client, parts):
    BusinessSettings.objects.update_or_create(pk=1, defaults={"stock_lead_time_min_days": 2, "stock_lead_time_max_days": 4})
    from django.core.cache import cache
    cache.clear()
    assert "2–4 ish kunida tayyor" in client.get(parts[0].get_absolute_url()).content.decode()
