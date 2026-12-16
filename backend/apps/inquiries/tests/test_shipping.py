"""Mijoz variant tanlash sahifasi: qism narxi va chet eldan olib kelish alohida; eski variantlar migratsiyasi."""

import pytest
from django.utils import translation

from apps.inquiries.models import Inquiry
from apps.orders.models import Order
from conftest import add_quote

pytestmark = pytest.mark.django_db


@pytest.fixture
def two_methods(inquiry):
    items = list(inquiry.items.all())
    air = add_quote(items[0], 5_000_000, shipping_method="air", shipping_price=600_000, shipping_cost=500_000,
                    lead_time=(7, 10))
    road = add_quote(items[0], 5_000_000, shipping_method="road", shipping_price=200_000, shipping_cost=150_000,
                     lead_time=(15, 21))
    inquiry.set_status(Inquiry.Status.QUOTED)
    return inquiry, air, road


def _url(inquiry):
    with translation.override("en"):
        return inquiry.get_public_url()


def _choose(inquiry, quote, region):
    data = {"delivery_method": "taxi", "region": str(region.pk), "city": "Chilonzor", "address": "1-uy",
            "consent": "on"}
    for item in inquiry.items.all():
        data[f"item_{item.pk}"] = "none"
    data[f"item_{quote.item_id}"] = str(quote.pk)
    return data


def test_option_cards_show_goods_shipping_and_total(client, two_methods):
    inquiry, air, road = two_methods
    html = client.get(_url(inquiry)).content.decode()
    # Har bir variantda: tovar, olib kelish usuli va narxi, variant jami; radio summalari JS uchun
    assert f'value="{air.pk}" data-goods="10000000" data-shipping="600000"' in html
    assert f'value="{road.pk}" data-goods="10000000" data-shipping="200000"' in html
    assert "Air cargo" in html and "Road cargo (truck)" in html
    assert "10\xa0600\xa0000" in html and "10\xa0200\xa0000" in html  # variant jami
    assert "Total for this option" in html
    assert "data-shipping-total" in html and "data-goods-total" in html
    # Sozlamalar JS ga beriladi (standart: chegara va oldindan to'lov faqat tovardan)
    assert 'data-threshold-shipping="0"' in html and 'data-advance-shipping="0"' in html


def test_customer_chooses_cheaper_shipping_method(client, two_methods, region):
    inquiry, _air, road = two_methods
    response = client.post(_url(inquiry), _choose(inquiry, road, region))
    assert response.status_code == 302
    order = Order.objects.get()
    item = order.items.get()
    assert item.quote_id == road.pk
    assert item.shipping_method == "road" and item.shipping_price == 200_000
    assert order.goods_total == 10_000_000
    assert order.shipping_total == 200_000
    assert order.total == 10_200_000
    assert order.advance_amount == 3_000_000  # 30% faqat tovardan


def test_server_recomputes_totals_on_error(client, two_methods, region):
    inquiry, air, _road = two_methods
    data = _choose(inquiry, air, region)
    data.pop("consent")
    response = client.post(_url(inquiry), data)
    assert response.status_code == 400
    totals = response.context["totals"]
    assert totals["goods"] == 10_000_000 and totals["shipping"] == 600_000 and totals["total"] == 10_600_000
    assert totals["advance"] == 3_000_000
    html = response.content.decode()
    assert "10\xa0600\xa0000" in html


def test_both_methods_cannot_be_chosen_for_one_part(client, two_methods, region):
    # Bitta qism uchun bitta radio — ikkinchisi yuborilsa ham faqat oxirgisi olinadi (forma bitta qiymat beradi)
    inquiry, air, road = two_methods
    item = inquiry.items.first()
    data = _choose(inquiry, air, region)
    data[f"item_{item.pk}"] = [str(air.pk), str(road.pk)]
    client.post(_url(inquiry), data)
    order = Order.objects.get()
    assert order.items.count() == 1


def test_info_pages_explain_separate_shipping(client):
    with translation.override("en"):
        from django.urls import reverse

        delivery, payment = reverse("pages:delivery"), reverse("pages:payment")
    html = client.get(delivery).content.decode()
    assert "Shipping from abroad" in html
    assert "goods + shipping from abroad + delivery to the region" in html
    html = client.get(payment).content.decode()
    assert "The advance percent is taken from the goods total only" in html
