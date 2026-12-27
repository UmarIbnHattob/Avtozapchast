"""Chet eldan olib kelish narxi qism narxidan alohida: buyurtma summalari, oldindan to'lov, bekor qilish, qaytarish."""

import pytest

from apps.core.models import BusinessSettings
from apps.inquiries.models import Inquiry, Quote
from apps.orders import services
from apps.orders.models import Order, Payment, ReturnRequest
from conftest import add_quote

pytestmark = pytest.mark.django_db


@pytest.fixture
def shipping_inquiry(inquiry):
    """1-qism (2 dona): bitta variant, ikki xil olib kelish usuli; 2-qism (1 dona) — avtokargo."""
    items = list(inquiry.items.all())
    air = add_quote(items[0], 5_000_000, shipping_method="air", shipping_price=600_000, shipping_cost=500_000,
                    lead_time=(7, 10))
    road = add_quote(items[0], 5_000_000, shipping_method="road", shipping_price=200_000, shipping_cost=150_000,
                     lead_time=(15, 21))
    oil = add_quote(items[1], 200_000, number="04152-YZZA1", shipping_method="road", shipping_price=50_000,
                    shipping_cost=40_000)
    inquiry.set_status(Inquiry.Status.QUOTED)
    return inquiry, air, road, oil


def _settings(**values):
    settings = BusinessSettings.get()
    for key, value in values.items():
        setattr(settings, key, value)
    settings.save()
    return settings


# --- Variant xususiyatlari ---------------------------------------------------------------


def test_quote_totals_are_separate(shipping_inquiry):
    _inquiry, air, _road, _oil = shipping_inquiry
    assert air.line_total == 10_000_000  # faqat tovar: 5 000 000 × 2
    assert air.customer_total == 10_600_000  # + olib kelish (butun qator uchun)
    assert air.goods_cost_total == 2_500_000  # 100 USD × 12 500 × 2, olib kelishsiz
    assert air.cost_uzs_total == 3_000_000
    assert air.goods_profit == 7_500_000
    assert air.shipping_profit == 100_000
    assert air.profit_total == 7_600_000
    assert str(air.shipping_label) == str(Quote.ShippingMethod.AIR.label)


# --- Oldindan to'lov ---------------------------------------------------------------------


def test_advance_terms_goods_only_by_default():
    # Chegara va foiz faqat tovar summasidan: olib kelish va viloyatga yetkazish hisobga olinmaydi
    assert services.advance_terms(50_000_000, 5_000_000, 1_000_000) == (30, 15_000_000)
    assert services.advance_terms(50_000_001, 5_000_000) == (50, 25_000_001)


def test_threshold_includes_shipping_and_delivery_when_enabled():
    _settings(threshold_includes_delivery=True)
    # 49 000 000 + 800 000 + 300 000 > 50 000 000 → yuqori foiz, lekin summa baribir faqat tovardan
    assert services.advance_terms(49_000_000, 800_000, 300_000) == (50, 24_500_000)
    assert services.advance_terms(49_000_000, 800_000, 200_000)[0] == 30


def test_advance_includes_shipping_when_enabled():
    _settings(advance_includes_shipping=True)
    # Foiz tovar + olib kelishdan; viloyatga yetkazish kirmaydi; chegara hali ham faqat tovardan
    assert services.advance_terms(10_000_000, 1_000_000, 500_000) == (30, 3_300_000)
    assert services.advance_terms(49_900_000, 1_000_000)[0] == 30


def test_selection_totals(shipping_inquiry):
    _inquiry, air, _road, oil = shipping_inquiry
    totals = services.selection_totals([air, oil])
    assert totals == {
        "goods": 10_200_000, "shipping": 650_000, "total": 10_850_000,
        "advance_percent": 30, "advance": 3_060_000,
    }


# --- Buyurtma ----------------------------------------------------------------------------


def test_order_totals_goods_shipping_and_regional_delivery(shipping_inquiry):
    inquiry, air, _road, oil = shipping_inquiry
    order = services.confirm_order(services.create_order_from_quotes(inquiry, [air, oil]))
    items = {item.quote_id: item for item in order.items.all()}
    assert items[air.pk].shipping_price == 600_000
    assert items[air.pk].shipping_cost == 500_000
    assert items[air.pk].shipping_method == Quote.ShippingMethod.AIR
    assert items[air.pk].cost_uzs == 1_250_000  # qism tannarxi (1 dona), olib kelishsiz
    assert items[air.pk].customer_total == 10_600_000
    assert items[air.pk].profit == 10_600_000 - 2_500_000 - 500_000
    assert order.goods_total == 10_200_000
    assert order.shipping_total == 650_000
    assert order.total == 10_850_000
    assert (order.advance_percent, order.advance_amount) == (30, 3_060_000)  # faqat tovardan
    # Menejer viloyatga yetkazish narxini kiritadi → jami qayta hisoblanadi, oldindan to'lov o'zgarmaydi
    order.delivery_fee = 300_000
    order.save(update_fields=["delivery_fee"])
    services.recalculate_totals(order)
    order.refresh_from_db()
    assert order.total == 10_200_000 + 650_000 + 300_000
    assert order.advance_amount == 3_060_000
    assert order.balance_due == order.total


def test_lead_time_follows_chosen_shipping_method(shipping_inquiry):
    inquiry, _air, road, _oil = shipping_inquiry
    order = services.confirm_order(services.create_order_from_quotes(inquiry, [road]))
    assert services.order_lead_days(order) == (15, 21)
    assert order.shipping_total == 200_000


def test_two_shipping_methods_for_same_part_only_one_allowed(shipping_inquiry):
    from django.core.exceptions import ValidationError

    inquiry, air, road, _oil = shipping_inquiry
    with pytest.raises(ValidationError):
        services.create_order_from_quotes(inquiry, [air, road])


def test_balance_due_includes_shipping(shipping_inquiry, manager_user):
    inquiry, air, _road, oil = shipping_inquiry
    order = services.confirm_order(services.create_order_from_quotes(inquiry, [air, oil]))
    services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH, manager_user)
    order.refresh_from_db()
    assert order.balance_due == 10_850_000 - 3_060_000


# --- Bekor qilish ------------------------------------------------------------------------


def test_cancellation_commission_from_goods_total_only(shipping_inquiry, manager_user):
    inquiry, air, _road, oil = shipping_inquiry
    order = services.confirm_order(services.create_order_from_quotes(inquiry, [air, oil]))
    services.record_payment(order, Payment.Kind.ADVANCE, 4_000_000, Payment.Method.CASH, manager_user,
                            allow_overpayment=True)
    calc = services.calculate_cancellation(order, travel_costs=100_000)
    # 20% tovar summasidan (10 200 000), olib kelishsiz; to'langan summa (olib kelish uchun ham) "to'langan"ga kiradi
    assert calc.commission_amount == 2_040_000
    assert calc.advance_paid == 4_000_000
    assert calc.refund_amount == 4_000_000 - 100_000 - 2_040_000


# --- Qaytarish ---------------------------------------------------------------------------


def _completed(inquiry, quotes, user):
    order = services.confirm_order(services.create_order_from_quotes(inquiry, quotes))
    services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH, user)
    services.confirm_advance(order, user)
    for status in (Order.Status.ORDERED_ABROAD, Order.Status.ARRIVED, Order.Status.READY_FOR_PICKUP):
        services.change_status(order, status, user)
    order.refresh_from_db()
    services.record_payment(order, Payment.Kind.REMAINING, order.balance_due, Payment.Method.CASH, user)
    services.change_status(order, Order.Status.COMPLETED, user)
    order.refresh_from_db()
    return order


def test_return_customer_mistake_does_not_refund_shipping(shipping_inquiry, manager_user):
    inquiry, air, _road, oil = shipping_inquiry
    order = _completed(inquiry, [air, oil], manager_user)
    item = order.items.get(quote=air)
    calc = services.calculate_return(item, 1, ReturnRequest.Reason.CUSTOMER_ERROR)
    assert calc["shipping_amount"] == 0
    assert calc["base_amount"] == 5_000_000
    # Komissiya asosi — buyurtma tovar summasi (olib kelishsiz)
    assert calc["commission_base"] == 10_200_000
    assert calc["commission_amount"] == 2_040_000
    assert calc["refund_amount"] == 5_000_000 - 2_040_000


def test_return_defect_refunds_goods_and_shipping_share(shipping_inquiry, manager_user):
    inquiry, air, _road, oil = shipping_inquiry
    order = _completed(inquiry, [air, oil], manager_user)
    item = order.items.get(quote=air)
    calc = services.calculate_return(item, 1, ReturnRequest.Reason.DEFECT)
    assert calc["shipping_amount"] == 300_000  # 600 000 × 1/2
    assert calc["refund_amount"] == 5_300_000
    calc = services.calculate_return(item, 2, ReturnRequest.Reason.MANAGER_ERROR)
    assert calc["shipping_amount"] == 600_000
    assert calc["refund_amount"] == 10_600_000
    ret = services.create_return_request(item, 1, ReturnRequest.Reason.DEFECT, by_manager=True)
    assert ret.shipping_amount == 300_000 and ret.refund_amount == 5_300_000
    services.decide_return(ret, approve=True, user=manager_user)
    services.mark_return_refunded(ret, Payment.Method.CASH, manager_user)
    assert Payment.objects.get(order=order, kind=Payment.Kind.REFUND).amount == 5_300_000


def test_return_defect_without_shipping_refund_setting(shipping_inquiry, manager_user):
    inquiry, air, _road, oil = shipping_inquiry
    order = _completed(inquiry, [air, oil], manager_user)
    _settings(refund_shipping_on_defect=False)
    calc = services.calculate_return(order.items.get(quote=air), 2, ReturnRequest.Reason.DEFECT)
    assert calc["shipping_amount"] == 0
    assert calc["refund_amount"] == 10_000_000


def test_return_manager_error_commission_not_taken_from_shipping(shipping_inquiry, manager_user):
    inquiry, air, _road, oil = shipping_inquiry
    order = _completed(inquiry, [air, oil], manager_user)
    _settings(manager_error_return_commission_percent=10,
              return_commission_base=BusinessSettings.ReturnCommissionBase.ITEM)
    calc = services.calculate_return(order.items.get(quote=oil), 1, ReturnRequest.Reason.MANAGER_ERROR)
    # Asos — qism narxi (200 000), olib kelish narxi (50 000) komissiyaga kirmaydi, lekin qaytariladi
    assert calc["commission_base"] == 200_000
    assert calc["commission_amount"] == 20_000
    assert calc["refund_amount"] == 200_000 + 50_000 - 20_000


# --- Sahifalar ----------------------------------------------------------------------------


def test_order_page_shows_breakdown(client, shipping_inquiry):
    from django.utils import translation

    inquiry, air, _road, oil = shipping_inquiry
    order = services.confirm_order(services.create_order_from_quotes(inquiry, [air, oil]))
    with translation.override("en"):
        url = order.get_public_url()
    html = client.get(url).content.decode()
    assert "Shipping from abroad" in html
    assert "650\xa0000" in html  # olib kelish jami
    assert "10\xa0850\xa0000" in html  # jami
    assert "Air cargo" in html and "Road cargo (truck)" in html
    assert "agreed with the manager" in html  # viloyatga yetkazish hali kiritilmagan
