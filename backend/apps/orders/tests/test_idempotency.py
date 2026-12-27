"""Pul va holat amallarining takroriy / parallel chaqiruvga chidamliligi va to'lov qoidalari (QA review tuzatishlari)."""

import datetime as dt
import threading

import pytest
from django.core.exceptions import ValidationError
from django.db import connection
from django.utils import timezone

from apps.inquiries.models import Quote
from apps.orders import services
from apps.orders.models import Order, OrderCancellation, Payment, ReturnRequest



def _order(quoted_inquiry):
    quotes = list(Quote.objects.filter(item__inquiry=quoted_inquiry).order_by("id"))
    return services.confirm_order(services.create_order_from_quotes(quoted_inquiry, [quotes[0], quotes[2]]))


def _paid(order, user):
    services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH, user)
    services.confirm_advance(order, user)
    order.refresh_from_db()
    return order


def _completed(order, user):
    _paid(order, user)
    for status in (Order.Status.ORDERED_ABROAD, Order.Status.ARRIVED, Order.Status.READY_FOR_PICKUP):
        services.change_status(order, status, user)
    order.refresh_from_db()
    services.record_payment(order, Payment.Kind.REMAINING, order.balance_due, Payment.Method.CASH, user)
    services.change_status(order, Order.Status.COMPLETED, user)
    order.refresh_from_db()
    return order


def _refunds(order):
    return Payment.objects.filter(order=order, kind=Payment.Kind.REFUND).count()


# --- Ketma-ket takroriy chaqiruv (ikki marta bosish, eski obyekt) ----------------------------------


@pytest.mark.django_db
def test_cancellation_refund_recorded_once(quoted_inquiry, manager_user):
    order = _paid(_order(quoted_inquiry), manager_user)
    cancellation = services.cancel_order(order, "voz kechdi", 0, manager_user)
    stale = OrderCancellation.objects.get(pk=cancellation.pk)  # ikkinchi so'rov ko'rgan eski obyekt
    services.mark_cancellation_refunded(cancellation, Payment.Method.CASH, manager_user)
    with pytest.raises(ValidationError):
        services.mark_cancellation_refunded(stale, Payment.Method.CASH, manager_user)
    assert _refunds(order) == 1


@pytest.mark.django_db
def test_return_refund_recorded_once(quoted_inquiry, manager_user):
    order = _completed(_order(quoted_inquiry), manager_user)
    item = order.items.first()
    ret = services.create_return_request(item, 1, ReturnRequest.Reason.DEFECT, by_manager=True)
    services.decide_return(ret, True, user=manager_user)
    stale = ReturnRequest.objects.get(pk=ret.pk)
    services.mark_return_refunded(stale, Payment.Method.CASH, manager_user)
    with pytest.raises(ValidationError):
        services.mark_return_refunded(stale, Payment.Method.CASH, manager_user)
    assert _refunds(order) == 1


@pytest.mark.django_db
def test_decide_return_twice_with_stale_object(quoted_inquiry, manager_user):
    order = _completed(_order(quoted_inquiry), manager_user)
    ret = services.create_return_request(order.items.first(), 1, ReturnRequest.Reason.DEFECT, by_manager=True)
    stale = ReturnRequest.objects.get(pk=ret.pk)
    services.decide_return(ret, True, user=manager_user)
    with pytest.raises(ValidationError):
        services.decide_return(stale, False, user=manager_user)
    ret.refresh_from_db()
    assert ret.status == ReturnRequest.Status.APPROVED


@pytest.mark.django_db
def test_return_quantity_rechecked_with_stale_item(quoted_inquiry, manager_user):
    order = _completed(_order(quoted_inquiry), manager_user)
    item = order.items.get(quantity=2)
    services.create_return_request(item, 2, ReturnRequest.Reason.DEFECT, by_manager=True)
    with pytest.raises(ValidationError):
        services.create_return_request(item, 2, ReturnRequest.Reason.DEFECT, by_manager=True)
    assert ReturnRequest.objects.count() == 1


# --- To'lov qoidalari ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_payment_rejected_on_closed_order(quoted_inquiry, manager_user):
    order = _paid(_order(quoted_inquiry), manager_user)
    services.cancel_order(order, "voz kechdi", 0, manager_user)
    with pytest.raises(ValidationError):
        services.record_payment(order, Payment.Kind.ADVANCE, 1234, Payment.Method.CASH, manager_user)
    assert not Payment.objects.filter(amount=1234).exists()


@pytest.mark.django_db
def test_overpayment_needs_explicit_confirmation(quoted_inquiry, manager_user):
    order = _order(quoted_inquiry)  # jami 10 200 000
    with pytest.raises(ValidationError):
        services.record_payment(order, Payment.Kind.ADVANCE, 102_000_000, Payment.Method.CASH, manager_user)
    services.record_payment(
        order, Payment.Kind.ADVANCE, 10_300_000, Payment.Method.CASH, manager_user, allow_overpayment=True
    )
    assert order.amount_paid == 10_300_000


@pytest.mark.django_db
def test_payment_date_not_in_future(quoted_inquiry, manager_user):
    order = _order(quoted_inquiry)
    with pytest.raises(ValidationError):
        services.record_payment(
            order, Payment.Kind.ADVANCE, 1000, Payment.Method.CASH, manager_user,
            paid_at=timezone.localdate() + dt.timedelta(days=1),
        )


@pytest.mark.django_db
def test_void_payment(quoted_inquiry, manager_user):
    order = _order(quoted_inquiry)
    payment = services.record_payment(order, Payment.Kind.ADVANCE, 500_000, Payment.Method.CASH, manager_user)
    with pytest.raises(ValidationError):
        services.void_payment(payment, "  ", manager_user)  # sababsiz emas
    services.void_payment(payment, "bitta nol ortiqcha", manager_user)
    payment.refresh_from_db()
    assert payment.status == Payment.Status.CANCELLED
    assert "bitta nol ortiqcha" in payment.note
    assert order.amount_paid == 0
    with pytest.raises(ValidationError):
        services.void_payment(payment, "yana", manager_user)


@pytest.mark.django_db
def test_void_confirmed_advance_returns_order_to_awaiting(quoted_inquiry, manager_user):
    order = _order(quoted_inquiry)
    payment = services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH, manager_user)
    extra = services.record_payment(order, Payment.Kind.REMAINING, 1000, Payment.Method.CASH, manager_user)
    order = services.confirm_advance(order, manager_user)
    services.void_payment(extra, "ortiqcha", manager_user)
    order.refresh_from_db()
    assert order.status == Order.Status.ADVANCE_RECEIVED  # qolgan to'lov avansga yetadi

    services.void_payment(payment, "sinov edi", manager_user)
    order.refresh_from_db()
    assert order.status == Order.Status.AWAITING_ADVANCE
    assert (order.advance_paid_at, order.expected_from, order.expected_to) == (None, None, None)
    assert order.advance_due == order.advance_amount
    log = order.status_logs.order_by("-pk").first()
    assert log.status == Order.Status.AWAITING_ADVANCE and "sinov edi" in log.note and log.changed_by == manager_user

    # To'g'ri summa qayta yozilib, yana tasdiqlanadi
    services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH, manager_user)
    order = services.confirm_advance(order, manager_user)
    assert order.status == Order.Status.ADVANCE_RECEIVED and order.expected_from


@pytest.mark.django_db
def test_void_after_ordered_abroad_keeps_status(quoted_inquiry, manager_user):
    order = _order(quoted_inquiry)
    payment = services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH, manager_user)
    services.confirm_advance(order, manager_user)
    services.change_status(order, Order.Status.ORDERED_ABROAD, manager_user)
    services.void_payment(payment, "xato", manager_user)
    order.refresh_from_db()
    assert order.status == Order.Status.ORDERED_ABROAD and order.balance_due == order.total


@pytest.mark.django_db
def test_confirm_advance_counts_payment_recorded_as_remaining(quoted_inquiry, manager_user):
    order = _order(quoted_inquiry)
    services.record_payment(order, Payment.Kind.REMAINING, order.advance_amount, Payment.Method.CASH, manager_user)
    order = services.confirm_advance(order, manager_user)
    assert order.status == Order.Status.ADVANCE_RECEIVED


@pytest.mark.django_db
def test_confirm_advance_partial_requires_some_payment(quoted_inquiry, manager_user):
    order = _order(quoted_inquiry)
    with pytest.raises(ValidationError):
        services.confirm_advance(order, manager_user, allow_partial=True)
    services.record_payment(order, Payment.Kind.ADVANCE, 100_000, Payment.Method.CASH, manager_user)
    with pytest.raises(ValidationError):
        services.confirm_advance(order, manager_user)  # to'liq emas, qisman ruxsat yo'q
    order = services.confirm_advance(order, manager_user, allow_partial=True)
    assert order.status == Order.Status.ADVANCE_RECEIVED


@pytest.mark.django_db
def test_confirm_advance_date_checks(quoted_inquiry, manager_user):
    order = _order(quoted_inquiry)
    today = timezone.localdate()
    services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH, manager_user,
                            paid_at=today - dt.timedelta(days=2))
    with pytest.raises(ValidationError):
        services.confirm_advance(order, manager_user, paid_on=today + dt.timedelta(days=30))
    with pytest.raises(ValidationError):
        services.confirm_advance(order, manager_user, paid_on=today - dt.timedelta(days=10))  # to'lovdan oldin
    order = services.confirm_advance(order, manager_user, paid_on=today)
    assert order.advance_paid_at == today


@pytest.mark.django_db
def test_expected_dates_use_longest_quote_lead_time(quoted_inquiry, manager_user):
    from apps.core.services import lead_time_range

    Quote.objects.filter(item__inquiry=quoted_inquiry).update(lead_time_min=10, lead_time_max=30)
    order = _paid(_order(quoted_inquiry), manager_user)
    assert (order.expected_from, order.expected_to) == lead_time_range(
        order.advance_paid_at, min_days=10, max_days=30
    )
    settings_range = lead_time_range(order.advance_paid_at)
    assert order.expected_to > settings_range[1]


# --- So'rov servislari -----------------------------------------------------------------------------


@pytest.mark.django_db
def test_inquiry_status_not_overwritten_after_acceptance(quoted_inquiry, manager_user):
    from apps.inquiries import services as inquiry_services
    from apps.inquiries.models import Inquiry

    stale = Inquiry.objects.get(pk=quoted_inquiry.pk)  # menejer sahifasida ochiq turgan eski obyekt
    _order(quoted_inquiry)
    with pytest.raises(ValidationError):
        inquiry_services.change_inquiry_status(stale, Inquiry.Status.NOT_FOUND, user=manager_user)
    with pytest.raises(ValidationError):
        inquiry_services.send_quotes(stale, user=manager_user)
    stale.refresh_from_db()
    assert stale.status == Inquiry.Status.ACCEPTED


@pytest.mark.django_db
def test_send_quotes_rejects_when_all_expired(quoted_inquiry, manager_user):
    from apps.inquiries import services as inquiry_services

    Quote.objects.filter(item__inquiry=quoted_inquiry).update(valid_until=timezone.localdate() - dt.timedelta(days=1))
    with pytest.raises(ValidationError):
        inquiry_services.send_quotes(quoted_inquiry, user=manager_user)


@pytest.mark.django_db
def test_change_inquiry_status_saves_only_changed_fields(inquiry, manager_user):
    from apps.inquiries import services as inquiry_services
    from apps.inquiries.models import Inquiry

    stale = Inquiry.objects.get(pk=inquiry.pk)
    Inquiry.objects.filter(pk=inquiry.pk).update(customer_comment="yangi izoh")
    result = inquiry_services.change_inquiry_status(stale, Inquiry.Status.NEEDS_INFO, user=manager_user,
                                                    message="VIN yuboring")
    assert result.status == Inquiry.Status.NEEDS_INFO
    inquiry.refresh_from_db()
    assert inquiry.customer_comment == "yangi izoh"  # eski obyekt butunlay qayta yozilmadi
    assert inquiry.clarification_message == "VIN yuboring"


# --- Parallel so'rovlar (alohida ulanishlar, haqiqiy qatorli qulf) -----------------------------------
# Oqimlar test tranzaksiyasi ichidagi ma'lumotni ko'rmaydi, shuning uchun bu testlar haqiqatan commit qilingan
# ma'lumot bilan ishlaydi. `transaction=True` o'rniga o'z tozalashimiz: oxirida baza tozalanadi va boshlang'ich
# ma'lumot (data migratsiyalar) qayta yoziladi — `--reuse-db` bilan keyingi ishga tushirishlar buzilmasin.


def _reseed():
    from django.apps import apps as django_apps
    from django.db.migrations.loader import MigrationLoader
    from django.db.migrations.operations.special import RunPython

    loader = MigrationLoader(connection, ignore_no_migrations=True)
    seen = set()
    project_labels = {cfg.label for cfg in django_apps.get_app_configs() if cfg.name.startswith("apps.")}
    for leaf in loader.graph.leaf_nodes():
        for key in loader.graph.forwards_plan(leaf):
            if key in seen or key[0] not in project_labels:
                continue
            seen.add(key)
            for operation in loader.graph.nodes[key].operations:
                if isinstance(operation, RunPython):
                    operation.code(django_apps, None)


@pytest.fixture
def committed_db(django_db_setup, django_db_blocker):
    from django.core.cache import cache
    from django.core.management import call_command

    with django_db_blocker.unblock():
        _reseed()
        try:
            yield
        finally:
            connection.close()
            call_command("flush", interactive=False, verbosity=0)
            _reseed()
            cache.clear()


def _committed_order(completed=False):
    from django.contrib.auth import get_user_model

    from apps.customers.models import Customer
    from apps.inquiries.models import Inquiry
    from apps.inquiries.services import create_inquiry
    from conftest import add_quote

    user = get_user_model().objects.create_user(username="parallel", password="x", role="manager", is_staff=True)
    customer = Customer.objects.create(phone="+998901112233", name="Parallel")
    inquiry = create_inquiry(
        customer, [{"name": "Amortizator", "quantity": 2}, {"name": "Filtr"}], channel="site", notify=False
    )
    items = list(inquiry.items.all())
    add_quote(items[0], 5_000_000)
    add_quote(items[1], 200_000)
    inquiry.set_status(Inquiry.Status.QUOTED)
    order = services.confirm_order(services.create_order_from_quotes(inquiry, list(Quote.objects.filter(item__inquiry=inquiry))))
    order = _completed(order, user) if completed else _paid(order, user)
    return order, user


def _run_parallel(func, count=6):
    barrier = threading.Barrier(count)
    errors = []

    def worker():
        try:
            barrier.wait(timeout=10)
            func()
        except ValidationError as exc:
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=worker) for _ in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    return errors


def test_parallel_cancellation_refund_recorded_once(committed_db):
    order, user = _committed_order()
    cancellation = services.cancel_order(order, "voz kechdi", 0, user)
    errors = _run_parallel(
        lambda: services.mark_cancellation_refunded(
            OrderCancellation.objects.get(pk=cancellation.pk), Payment.Method.CASH, user
        )
    )
    assert _refunds(order) == 1
    assert len(errors) == 5


def test_parallel_return_requests_do_not_exceed_quantity(committed_db):
    order, user = _committed_order(completed=True)
    item = order.items.get(quantity=2)
    _run_parallel(lambda: services.create_return_request(item, 2, ReturnRequest.Reason.DEFECT, by_manager=True), 5)
    assert ReturnRequest.objects.filter(order_item=item).count() == 1


def test_parallel_return_refund_recorded_once(committed_db):
    order, user = _committed_order(completed=True)
    ret = services.create_return_request(order.items.first(), 1, ReturnRequest.Reason.DEFECT, by_manager=True)
    services.decide_return(ret, True, user=user)
    _run_parallel(lambda: services.mark_return_refunded(ReturnRequest.objects.get(pk=ret.pk), Payment.Method.CASH, user))
    assert _refunds(order) == 1


def test_parallel_payments_cannot_overpay(committed_db):
    order, user = _committed_order()
    due = Order.objects.get(pk=order.pk).balance_due
    _run_parallel(lambda: services.record_payment(order, Payment.Kind.REMAINING, due, Payment.Method.CASH, user), 4)
    assert Order.objects.get(pk=order.pk).balance_due == 0
    assert Payment.objects.filter(order=order, kind=Payment.Kind.REMAINING).count() == 1
