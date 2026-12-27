"""Menejer paneli: variantda qism narxi va chet eldan olib kelish alohida (shakl, preview, nusxa, buyurtma)."""

import datetime as dt

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.inquiries.models import Inquiry, Quote
from apps.orders import services as order_services
from apps.suppliers.models import CountryLogistics, CurrencyRate, Supplier
from conftest import add_quote

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff_client(client, manager_user):
    client.force_login(manager_user)
    return client


def _quote_data(item, prefix=None, **overrides):
    prefix = prefix or f"q{item.pk}"
    data = {
        "kind": "original", "brand_name": "Toyota", "part_number": "48510-60320", "supplier": "",
        "cost": "100", "currency": "USD", "markup_percent": "20", "sale_price": "",
        "shipping_method": "air", "shipping_note": "", "weight_kg": "", "shipping_cost": "", "shipping_price": "",
        "lead_time_min": "7", "lead_time_max": "10",
        "valid_until": (timezone.localdate() + dt.timedelta(days=7)).isoformat(), "note": "",
    }
    data.update(overrides)
    return {f"{prefix}-{k}": v for k, v in data.items()}


def test_quote_add_with_separate_shipping(staff_client, inquiry, usd_rate):
    item = inquiry.items.first()  # soni 2
    response = staff_client.post(
        reverse("manager:quote_add", kwargs={"item_pk": item.pk}),
        _quote_data(item, shipping_cost="450 000", shipping_price="600 000"),
    )
    assert response.status_code == 302
    quote = Quote.objects.get()
    assert quote.sale_price == 1_500_000  # 100 × 12 500 × 1,2 — olib kelishsiz
    assert quote.shipping_method == Quote.ShippingMethod.AIR
    assert quote.shipping_cost == 450_000
    assert quote.shipping_price == 600_000
    assert quote.customer_total == 3_600_000
    assert (quote.lead_time_min, quote.lead_time_max) == (7, 10)


def test_quote_add_two_methods_for_same_part(staff_client, inquiry, usd_rate):
    item = inquiry.items.first()
    url = reverse("manager:quote_add", kwargs={"item_pk": item.pk})
    staff_client.post(url, _quote_data(item, shipping_price="600000"))
    staff_client.post(url, _quote_data(item, shipping_method="road", shipping_price="200000",
                                       lead_time_min="15", lead_time_max="21"))
    quotes = {q.shipping_method: q for q in item.quotes.all()}
    assert set(quotes) == {"air", "road"}
    assert quotes["air"].sale_price == quotes["road"].sale_price
    assert quotes["road"].shipping_price == 200_000 and quotes["road"].lead_time_max == 21


def test_shipping_price_defaults_to_rounded_cost(staff_client, inquiry, usd_rate):
    item = inquiry.items.first()
    staff_client.post(reverse("manager:quote_add", kwargs={"item_pk": item.pk}),
                      _quote_data(item, shipping_cost="450 300"))
    quote = Quote.objects.get()
    assert quote.shipping_cost == 450_300
    assert quote.shipping_price == 451_000  # narx yaxlitlash qadami (1000) bo'yicha yuqoriga


def test_shipping_method_required_and_other_needs_note(staff_client, inquiry, usd_rate):
    item = inquiry.items.first()
    url = reverse("manager:quote_add", kwargs={"item_pk": item.pk})
    response = staff_client.post(url, _quote_data(item, shipping_method=""))
    assert response.status_code == 200 and "shipping_method" in response.context["items"][0].quote_form.errors
    response = staff_client.post(url, _quote_data(item, shipping_method="other"))
    assert "shipping_note" in response.context["items"][0].quote_form.errors
    response = staff_client.post(url, _quote_data(item, shipping_method="other", shipping_note="Cargo-24, Urumchi"))
    assert response.status_code == 302
    assert "Cargo-24" in Quote.objects.get().shipping_label


def test_preview_shows_goods_shipping_profit_and_advance(staff_client, inquiry, usd_rate):
    item = inquiry.items.first()  # soni 2
    other = inquiry.items.exclude(pk=item.pk).get()
    add_quote(other, 200_000, shipping_price=50_000, shipping_cost=40_000)
    response = staff_client.post(
        reverse("manager:price_preview", kwargs={"item_pk": item.pk}),
        _quote_data(item, shipping_cost="450000", shipping_price="600000"),
    )
    ctx = response.context
    assert ctx["sale_price"] == 1_500_000
    assert ctx["line_total"] == 3_000_000
    assert ctx["goods_profit"] == 500_000
    assert ctx["shipping"].cost == 450_000 and ctx["shipping"].price == 600_000
    assert ctx["shipping"].profit == 150_000
    assert ctx["customer_total"] == 3_600_000
    assert ctx["profit_total"] == 650_000
    # Butun so'rov: tovar 3 000 000 + 200 000; olib kelish 600 000 + 50 000; oldindan to'lov faqat tovardan
    assert ctx["goods_total"] == 3_200_000 and ctx["shipping_total"] == 650_000
    assert ctx["request_total"] == 3_850_000
    assert ctx["advance_amount"] == 960_000
    html = response.content.decode()
    assert "3\xa0600\xa0000" in html


def test_preview_warns_free_shipping(staff_client, inquiry, usd_rate):
    item = inquiry.items.first()
    response = staff_client.post(reverse("manager:price_preview", kwargs={"item_pk": item.pk}), _quote_data(item))
    assert response.context["shipping"].price == 0
    assert "preview-error" in response.content.decode()


def test_shipping_cost_suggested_by_weight(staff_client, inquiry, usd_rate):
    item = inquiry.items.first()  # soni 2
    supplier = Supplier.objects.create(name="Dubai Parts", country="AE", currency="USD")
    CountryLogistics.objects.create(country="AE", cost_per_kg="6.5", currency="USD")
    data = _quote_data(item, supplier=supplier.pk, weight_kg="1,5")
    response = staff_client.post(reverse("manager:price_preview", kwargs={"item_pk": item.pk}), data)
    shipping = response.context["shipping"]
    # 1,5 kg × 2 dona × 6,5 USD × 12 500 = 243 750
    assert shipping.suggested_cost == 243_750 and shipping.cost_auto
    assert shipping.price == 244_000 and shipping.price_auto
    # Menejer xarajatni qo'lda yozsa — taklif ustidan yoziladi
    response = staff_client.post(reverse("manager:price_preview", kwargs={"item_pk": item.pk}),
                                 _quote_data(item, supplier=supplier.pk, weight_kg="1.5", shipping_cost="300000"))
    assert response.context["shipping"].cost == 300_000 and not response.context["shipping"].cost_auto
    # Saqlashda ham xuddi shu hisob
    staff_client.post(reverse("manager:quote_add", kwargs={"item_pk": item.pk}), data)
    quote = Quote.objects.get()
    assert quote.weight_kg == 1.5 and quote.shipping_cost == 243_750 and quote.shipping_price == 244_000


def test_weight_suggestion_without_logistics_or_rate(staff_client, inquiry, usd_rate):
    item = inquiry.items.first()
    supplier = Supplier.objects.create(name="China Parts", country="CN", currency="USD")
    url = reverse("manager:price_preview", kwargs={"item_pk": item.pk})
    response = staff_client.post(url, _quote_data(item, supplier=supplier.pk, weight_kg="2"))
    assert response.context["shipping"].suggested_cost is None
    assert response.context["shipping"].logistics_error
    CountryLogistics.objects.create(country="CN", cost_per_kg="4", currency="CNY")
    response = staff_client.post(url, _quote_data(item, supplier=supplier.pk, weight_kg="2"))
    assert response.context["shipping"].suggested_cost is None and "CNY" in response.context["shipping"].logistics_error
    CurrencyRate.objects.create(date=timezone.localdate(), currency="CNY", rate="1750")
    response = staff_client.post(url, _quote_data(item, supplier=supplier.pk, weight_kg="2"))
    assert response.context["shipping"].suggested_cost == 2 * 2 * 4 * 1750


def test_quote_edit_keeps_auto_shipping_fields_empty(staff_client, inquiry, usd_rate):
    item = inquiry.items.first()
    staff_client.post(reverse("manager:quote_add", kwargs={"item_pk": item.pk}),
                      _quote_data(item, shipping_cost="450300"))
    quote = Quote.objects.get()
    form = staff_client.get(reverse("manager:quote_edit", kwargs={"pk": quote.pk})).context["form"]
    assert form.initial["shipping_price"] is None  # xarajatdan avtomatik — tahrirda ham avtomatik qoladi
    assert form.initial.get("shipping_cost", quote.shipping_cost) == 450_300
    data = {k.replace(f"q{item.pk}-", "q-"): v for k, v in _quote_data(
        item, shipping_cost="500000", shipping_price="700000", shipping_method="road").items()}
    response = staff_client.post(reverse("manager:quote_edit", kwargs={"pk": quote.pk}), data)
    assert response.status_code == 302
    quote.refresh_from_db()
    assert (quote.shipping_method, quote.shipping_cost, quote.shipping_price) == ("road", 500_000, 700_000)


def test_copy_option_with_another_shipping_method(staff_client, inquiry, usd_rate):
    item = inquiry.items.first()
    supplier = Supplier.objects.create(name="Dubai Parts", country="AE", currency="USD")
    source = add_quote(item, 1_700_000, brand="KYB", number="339101", shipping_price=600_000)
    source.supplier = supplier
    source.save()
    url = reverse("manager:inquiry", kwargs={"pk": inquiry.pk})
    response = staff_client.get(url, {"item": item.pk, "copy": source.pk, "method": "road"})
    page_item = next(i for i in response.context["items"] if i.pk == item.pk)
    assert page_item.copy_source == source and page_item.form_open
    initial = page_item.quote_form.initial
    assert initial["shipping_method"] == "road"
    assert initial["brand_name"] == "KYB" and initial["part_number"] == "339101"
    assert initial["supplier"] == supplier.pk
    assert initial["sale_price"] == 1_700_000  # qo'lda qo'yilgan narx nusxada saqlanadi
    assert "shipping_price" not in initial  # olib kelish narxi yangi usul uchun qayta kiritiladi
    assert Quote.objects.count() == 1  # hech narsa saqlanmagan
    # Nusxa tugmalarida variantning o'z usuli yo'q
    quote_in_page = page_item.quotes.all()[0]
    assert "air" not in [value for value, _label in quote_in_page.shipping_alternatives]
    # Noto'g'ri usul — oddiy shakl
    response = staff_client.get(url, {"item": item.pk, "copy": source.pk, "method": "teleport"})
    assert next(i for i in response.context["items"] if i.pk == item.pk).copy_source is None


def test_inquiry_page_shows_shipping_of_quotes(staff_client, inquiry):
    item = inquiry.items.first()
    quote = add_quote(item, 1_500_000, shipping_method="sea", shipping_price=120_000, shipping_cost=100_000)
    html = staff_client.get(reverse("manager:inquiry", kwargs={"pk": inquiry.pk})).content.decode()
    # Boshqa usul bilan nusxa tugmalari (o'z usuli — "sea" — ro'yxatda yo'q)
    assert f"copy={quote.pk}&amp;method=air" in html and f"copy={quote.pk}&amp;method=sea" not in html
    assert "120\xa0000" in html
    assert "3\xa0120\xa0000" in html  # 1 500 000 × 2 + 120 000


def test_order_detail_shows_shipping_breakdown(staff_client, inquiry):
    items = list(inquiry.items.all())
    air = add_quote(items[0], 5_000_000, shipping_price=600_000, shipping_cost=500_000)
    inquiry.set_status(Inquiry.Status.QUOTED)
    order = order_services.confirm_order(order_services.create_order_from_quotes(inquiry, [air]))
    response = staff_client.get(reverse("manager:order", kwargs={"pk": order.pk}))
    assert response.status_code == 200
    html = response.content.decode()
    assert "600\xa0000" in html and "10\xa0600\xa0000" in html
    # Ichki foyda: tovar (10 000 000 − 2 500 000) + olib kelish (600 000 − 500 000)
    assert response.context["profit"] == 7_600_000
