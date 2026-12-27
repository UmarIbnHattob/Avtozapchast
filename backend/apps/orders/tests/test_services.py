import datetime as dt

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.catalog.models import Brand, Part, PartFitment
from apps.core.models import BusinessSettings
from apps.inquiries.models import Inquiry, Quote
from apps.orders import services
from apps.orders.models import Order, Payment, ReturnRequest
from conftest import add_quote

pytestmark = pytest.mark.django_db


def test_advance_terms_threshold_inclusive():
    assert services.advance_terms(50_000_000) == (30, 15_000_000)
    assert services.advance_terms(50_000_001) == (50, 25_000_001)  # 25 000 000,5 → yuqoriga


def test_advance_terms_values():
    percent, amount = services.advance_terms(10_000_000)
    assert (percent, amount) == (30, 3_000_000)
    percent, amount = services.advance_terms(60_000_000)
    assert (percent, amount) == (50, 30_000_000)


def test_advance_terms_follow_settings():
    settings = BusinessSettings.get()
    settings.advance_threshold = 1_000_000
    settings.advance_percent_low = 40
    settings.save()
    assert services.advance_terms(1_000_000) == (40, 400_000)
    assert services.advance_terms(1_000_001)[0] == settings.advance_percent_high


def test_delivery_counts_only_when_enabled():
    settings = BusinessSettings.get()
    assert services.advance_terms(49_900_000, delivery_fee=200_000) == (30, 14_970_000)
    settings.threshold_includes_delivery = True
    settings.save()
    assert services.advance_terms(49_900_000, delivery_fee=200_000)[0] == 50


def _create_order(quoted_inquiry, pick=(0, 2)):
    quotes = list(Quote.objects.filter(item__inquiry=quoted_inquiry).order_by("id"))
    chosen = [quotes[i] for i in pick]
    return services.confirm_order(services.create_order_from_quotes(quoted_inquiry, chosen))


def test_create_order_from_quotes(quoted_inquiry):
    order = _create_order(quoted_inquiry)
    # 5 000 000 × 2 + 200 000 × 1
    assert order.goods_total == 10_200_000
    assert order.advance_percent == 30
    assert order.advance_amount == 3_060_000
    assert order.status == Order.Status.AWAITING_ADVANCE
    quoted_inquiry.refresh_from_db()
    assert quoted_inquiry.status == Inquiry.Status.ACCEPTED
    # Mijoz buyurtmasi menejer tasdig'ini kutadi, keyin oldindan to'lov (ikkalasi ham tarixda)
    assert list(order.status_logs.order_by("id").values_list("status", flat=True)) == ["to_confirm", "awaiting_advance"]


def test_cannot_choose_two_options_for_same_part(quoted_inquiry):
    with pytest.raises(ValidationError):
        _create_order(quoted_inquiry, pick=(0, 1))


def test_expired_quote_rejected(quoted_inquiry):
    Quote.objects.filter(item__inquiry=quoted_inquiry).update(valid_until=timezone.localdate() - dt.timedelta(days=1))
    with pytest.raises(ValidationError):
        _create_order(quoted_inquiry)


def test_confirm_advance_sets_expected_dates(quoted_inquiry, manager_user):
    order = _create_order(quoted_inquiry)
    with pytest.raises(ValidationError):
        services.confirm_advance(order, manager_user)
    services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH, manager_user,
                            paid_at=dt.date(2026, 12, 14))
    order = services.confirm_advance(order, manager_user)
    assert order.status == Order.Status.ADVANCE_RECEIVED
    assert order.advance_paid_at == dt.date(2026, 12, 14)
    assert order.expected_from == dt.date(2026, 12, 21)  # 5 ish kuni
    assert order.expected_to > order.expected_from


def test_status_transitions(quoted_inquiry, manager_user):
    order = _create_order(quoted_inquiry)
    with pytest.raises(ValidationError):
        services.change_status(order, Order.Status.IN_TRANSIT, manager_user)
    services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH)
    services.confirm_advance(order, manager_user)
    for status in (Order.Status.ORDERED_ABROAD, Order.Status.IN_TRANSIT, Order.Status.ARRIVED,
                   Order.Status.READY_FOR_PICKUP):
        order = services.change_status(order, status, manager_user)
    # to'liq to'lanmaguncha yakunlab bo'lmaydi
    with pytest.raises(ValidationError):
        services.change_status(order, Order.Status.COMPLETED, manager_user)
    services.record_payment(order, Payment.Kind.REMAINING, order.balance_due, Payment.Method.CASH)
    order = services.change_status(order, Order.Status.COMPLETED, manager_user)
    assert order.handed_over_at == timezone.localdate()
    assert order.closed_at is not None


def test_cancellation_formula_example_from_docs(quoted_inquiry):
    """docs/03: tovar 10 000 000, oldindan 3 000 000, yo'lkira 500 000 → qaytariladi 500 000."""
    order = _create_order(quoted_inquiry, pick=(1, 2))  # 3 000 000 × 2 + 200 000 = 6 200 000
    order.items.all().delete()
    from apps.orders.models import OrderItem

    OrderItem.objects.create(order=order, name="Test", price=10_000_000, quantity=1)
    # Hali hech narsa to'lanmagan — oldindan to'lov buyurtma qoidalari bo'yicha aniq so'rov bilan qayta hisoblanadi
    services.recalculate_totals(order, recompute_advance=True)
    assert order.advance_amount == 3_000_000
    services.record_payment(order, Payment.Kind.ADVANCE, 3_000_000, Payment.Method.CASH)
    calc = services.calculate_cancellation(order, 500_000)
    assert calc.commission_amount == 2_000_000
    assert calc.refund_amount == 500_000
    assert calc.shortfall == 0


def test_cancellation_never_negative(quoted_inquiry):
    order = _create_order(quoted_inquiry)
    services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH)
    calc = services.calculate_cancellation(order, 2_000_000)
    assert calc.refund_amount == 0
    assert calc.shortfall > 0


def test_cancellation_without_payment_has_no_commission(quoted_inquiry, manager_user):
    order = _create_order(quoted_inquiry)
    cancellation = services.cancel_order(order, "Mijoz voz kechdi", 0, manager_user)
    assert cancellation.commission_amount == 0
    assert cancellation.refund_amount == 0
    order.refresh_from_db()
    assert order.status == Order.Status.CANCELLED


def _completed_order(quoted_inquiry, user):
    order = _create_order(quoted_inquiry)
    services.record_payment(order, Payment.Kind.ADVANCE, order.total, Payment.Method.CASH)
    services.confirm_advance(order, user)
    for status in (Order.Status.ORDERED_ABROAD, Order.Status.ARRIVED, Order.Status.SHIPPED_TO_REGION,
                   Order.Status.COMPLETED):
        order = services.change_status(order, status, user)
    return order


def test_return_customer_error_commission(quoted_inquiry, manager_user):
    """Biznes egasi qarori: mijoz xatosida 20% buyurtmaning umumiy tovar summasidan olinadi."""
    order = _completed_order(quoted_inquiry, manager_user)
    assert order.goods_total == 10_200_000
    assert BusinessSettings.get().return_commission_base == BusinessSettings.ReturnCommissionBase.GOODS_TOTAL
    item = order.items.get(price=5_000_000)
    ret = services.create_return_request(item, 1, ReturnRequest.Reason.CUSTOMER_ERROR, "Xato oldim")
    assert ret.base_amount == 5_000_000
    assert ret.commission_base == 10_200_000
    assert ret.commission_withheld_before == 0
    assert ret.commission_amount == 2_040_000  # 10 200 000 × 20%
    assert ret.refund_amount == 2_960_000
    with pytest.raises(ValidationError):
        services.create_return_request(item, 2, ReturnRequest.Reason.DEFECT)  # 1 dona qoldi


def test_return_commission_not_withheld_twice(quoted_inquiry, manager_user):
    """Bir buyurtmadan bir necha marta qaytarilsa, jami komissiya tovar summasi × foizdan oshmaydi."""
    order = _completed_order(quoted_inquiry, manager_user)
    cheap = order.items.get(price=200_000)
    expensive = order.items.get(price=5_000_000)
    first = services.create_return_request(cheap, 1, ReturnRequest.Reason.CUSTOMER_ERROR)
    assert (first.commission_amount, first.refund_amount) == (200_000, 0)  # komissiya qism narxidan oshmaydi
    second = services.create_return_request(expensive, 1, ReturnRequest.Reason.CUSTOMER_ERROR)
    assert second.commission_withheld_before == 200_000
    assert (second.commission_amount, second.refund_amount) == (1_840_000, 3_160_000)
    third = services.create_return_request(expensive, 1, ReturnRequest.Reason.CUSTOMER_ERROR)
    assert third.commission_withheld_before == 2_040_000
    assert (third.commission_amount, third.refund_amount) == (0, 5_000_000)
    # qaror qabul qilinganda qayta hisoblanadi, natija o'zgarmaydi
    for ret in (first, second, third):
        ret = services.decide_return(ret, True, user=manager_user)
        services.mark_return_refunded(ret, Payment.Method.CASH, manager_user)
    total_commission = sum(ReturnRequest.objects.values_list("commission_amount", flat=True))
    assert total_commission == 2_040_000
    order.refresh_from_db()
    assert order.amount_refunded == order.goods_total - 2_040_000
    assert order.status == Order.Status.RETURNED


def test_return_rejection_recalculates_pending(quoted_inquiry, manager_user):
    order = _completed_order(quoted_inquiry, manager_user)
    first = services.create_return_request(order.items.get(price=200_000), 1, ReturnRequest.Reason.CUSTOMER_ERROR)
    second = services.create_return_request(order.items.get(price=5_000_000), 1, ReturnRequest.Reason.CUSTOMER_ERROR)
    assert second.commission_amount == 1_840_000
    services.decide_return(first, False, user=manager_user)  # rad etildi — komissiya ushlanmaydi
    second.refresh_from_db()
    assert second.commission_withheld_before == 0
    assert (second.commission_amount, second.refund_amount) == (2_040_000, 2_960_000)


def test_return_reason_change_to_defect_recalculates(quoted_inquiry, manager_user):
    order = _completed_order(quoted_inquiry, manager_user)
    first = services.create_return_request(order.items.get(price=5_000_000), 1, ReturnRequest.Reason.CUSTOMER_ERROR)
    second = services.create_return_request(order.items.get(price=5_000_000), 1, ReturnRequest.Reason.CUSTOMER_ERROR)
    assert second.commission_amount == 0
    first = services.decide_return(first, True, reason=ReturnRequest.Reason.DEFECT, user=manager_user)
    assert (first.commission_amount, first.refund_amount) == (0, 5_000_000)
    second.refresh_from_db()
    assert (second.commission_amount, second.refund_amount) == (2_040_000, 2_960_000)


def test_return_zero_refund_needs_confirmation(quoted_inquiry, manager_user):
    order = _completed_order(quoted_inquiry, manager_user)
    cheap = order.items.get(price=200_000)
    calc = services.calculate_return(cheap, 1, ReturnRequest.Reason.CUSTOMER_ERROR)
    assert calc["no_refund"] and calc["refund_amount"] == 0 and calc["commission_nominal"] == 2_040_000
    with pytest.raises(ValidationError) as exc:
        services.create_return_request(cheap, 1, ReturnRequest.Reason.CUSTOMER_ERROR, confirm_zero_refund=False)
    assert exc.value.code == "zero_refund"
    assert not ReturnRequest.objects.exists()
    # nuqsonli qismda ogohlantirish kerak emas
    ret = services.create_return_request(cheap, 1, ReturnRequest.Reason.DEFECT, confirm_zero_refund=False)
    assert ret.refund_amount == 200_000


def test_return_manager_error_full_refund(quoted_inquiry, manager_user):
    order = _completed_order(quoted_inquiry, manager_user)
    ret = services.create_return_request(order.items.get(price=200_000), 1, ReturnRequest.Reason.MANAGER_ERROR)
    assert (ret.commission_percent, ret.commission_amount, ret.refund_amount) == (0, 0, 200_000)


def test_return_commission_base_item_setting(quoted_inquiry, manager_user):
    """Sozlamada "qism narxidan" tanlansa — komissiya qaytarilayotgan qism narxidan (eski qoida)."""
    settings = BusinessSettings.get()
    settings.return_commission_base = BusinessSettings.ReturnCommissionBase.ITEM
    settings.save()
    order = _completed_order(quoted_inquiry, manager_user)
    ret = services.create_return_request(order.items.get(price=5_000_000), 1, ReturnRequest.Reason.CUSTOMER_ERROR)
    assert (ret.commission_base, ret.commission_amount, ret.refund_amount) == (5_000_000, 1_000_000, 4_000_000)
    ret2 = services.create_return_request(order.items.get(price=5_000_000), 1, ReturnRequest.Reason.CUSTOMER_ERROR)
    assert (ret2.commission_withheld_before, ret2.commission_amount, ret2.refund_amount) == (0, 1_000_000, 4_000_000)
    ret3 = services.create_return_request(order.items.get(price=200_000), 1, ReturnRequest.Reason.CUSTOMER_ERROR)
    assert (ret3.commission_amount, ret3.refund_amount) == (40_000, 160_000)


def test_return_defect_full_refund_and_order_returned(quoted_inquiry, manager_user):
    order = _completed_order(quoted_inquiry, manager_user)
    returns = []
    for item in order.items.all():
        ret = services.create_return_request(item, item.quantity, ReturnRequest.Reason.DEFECT)
        assert ret.commission_amount == 0
        returns.append(ret)
    for ret in returns:
        services.decide_return(ret, True, user=manager_user)
        services.mark_return_refunded(ret, Payment.Method.CASH, manager_user)
    order.refresh_from_db()
    assert order.status == Order.Status.RETURNED
    assert order.amount_refunded == order.goods_total


def test_return_period_expired(quoted_inquiry, manager_user):
    order = _completed_order(quoted_inquiry, manager_user)
    Order.objects.filter(pk=order.pk).update(handed_over_at=timezone.localdate() - dt.timedelta(days=10))
    order.refresh_from_db()
    assert not services.can_request_return(order)
    with pytest.raises(ValidationError):
        services.create_return_request(order.items.first(), 1, ReturnRequest.Reason.DEFECT)


def test_add_item_to_catalog_creates_part_fitment_and_analog(quoted_inquiry, manager_user):
    original = Part.objects.create(
        brand=Brand.objects.create(name="Toyota", is_original=True),
        number="48510-60320",
        name="Amortizator",
    )
    order = _create_order(quoted_inquiry, pick=(1, 2))  # analog KYB tanlandi
    item = order.items.get(brand_name="KYB")
    part = services.add_item_to_catalog(item)
    assert part.brand.name == "KYB" and part.number_clean == "339101"
    assert part.show_in_catalog
    assert PartFitment.objects.filter(part=part, vin="JTMHV05J604123456").exists()
    assert original in list(part.analogs())
    # takroriy qo'shish yangi qism yaratmaydi
    assert services.add_item_to_catalog(item).pk == part.pk


def test_add_quote_helper_used(inquiry):
    quote = add_quote(inquiry.items.first(), 1000)
    assert quote.line_total == 2000
