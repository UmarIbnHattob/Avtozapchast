"""Menejer paneli: QA review (Fable) tuzatishlari uchun testlar."""

import datetime as dt
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Part
from apps.core.models import BusinessSettings, Holiday
from apps.inquiries.models import Inquiry, Quote
from apps.manager.forms import QuickAddForm, normalize_number, parse_parts
from apps.orders import services as order_services
from apps.orders.models import Order, OrderItem, Payment, Shipment
from apps.suppliers.models import CurrencyRate, Supplier

pytestmark = pytest.mark.django_db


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


def _completed_order(quoted_inquiry, user):
    order = _paid_order(quoted_inquiry, user)
    for status in (Order.Status.ORDERED_ABROAD, Order.Status.ARRIVED, Order.Status.READY_FOR_PICKUP):
        order_services.change_status(order, status, user)
    order.refresh_from_db()
    order_services.record_payment(order, Payment.Kind.REMAINING, order.balance_due, Payment.Method.CASH, user)
    order_services.change_status(order, Order.Status.COMPLETED, user)
    order.refresh_from_db()
    return order


def _quote_data(item, **overrides):
    data = {
        "kind": "original", "brand_name": "Toyota", "part_number": "48510-60320", "supplier": "",
        "cost": "100", "currency": "USD", "markup_percent": "20", "sale_price": "",
        "shipping_method": "air", "shipping_note": "", "weight_kg": "", "shipping_cost": "", "shipping_price": "",
        "lead_time_min": "5", "lead_time_max": "21",
        "valid_until": (timezone.localdate() + dt.timedelta(days=7)).isoformat(), "note": "",
    }
    data.update(overrides)
    return {f"q{item.pk}-{k}": v for k, v in data.items()}


def _messages(response):
    return [str(m) for m in response.context["messages"]]


def _warnings(response):
    # Matn tarjima qilinadi — daraja bo'yicha tekshiramiz
    return [str(m) for m in response.context["messages"] if m.level_tag == "warning"]


# --- Tez qo'shish: soni ------------------------------------------------------------------------------


@pytest.mark.parametrize("line,name,qty", [
    ("Kolodka bmw x5", "Kolodka bmw x5", 1),
    ("Bolt M8 x 20", "Bolt M8 x 20", 1),
    ("Moy filtri × 2", "Moy filtri", 2),
    ("Amortizator 2 ta", "Amortizator", 2),
    ("Svecha 4 dona", "Svecha", 4),
    ("Moy filtri *3", "Moy filtri", 3),
    ("Filtr, x2", "Filtr", 2),
    ("Fara BMW X5", "Fara BMW X5", 1),
])
def test_parse_parts_quantity_only_when_explicit(line, name, qty):
    assert parse_parts(line) == [{"name": name, "part_number": "", "quantity": qty}]


def test_parse_parts_quantity_before_part_number():
    assert parse_parts("Svecha 4 dona | 90919-01253") == [
        {"name": "Svecha", "part_number": "90919-01253", "quantity": 4}
    ]
    assert parse_parts("Filtr × 2 | 04152") == [{"name": "Filtr", "part_number": "04152", "quantity": 2}]


def test_quick_add_username_validated():
    base = {"channel": "instagram", "parts": "Fara"}
    form = QuickAddForm({**base, "username": '@qa_insta"><script>'})
    assert not form.is_valid() and "username" in form.errors
    form = QuickAddForm({**base, "username": "https://instagram.com/good.name_1/"})
    assert form.is_valid(), form.errors
    assert form.cleaned_data["username"] == "good.name_1"
    form = QuickAddForm({**base, "channel": "telegram", "username": "@abc"})  # Telegram: kamida 5 belgi
    assert not form.is_valid()


# --- Sonlarni normallashtirish -------------------------------------------------------------------------


def test_normalize_number():
    assert normalize_number("1 000 000", integer=True) == "1000000"
    assert normalize_number("1 600 000", integer=True) == "1600000"
    assert normalize_number("12700,50") == "12700.50"
    assert normalize_number("1.234,5") == "1234.5"
    assert normalize_number("1,000", integer=True) == "1000"


def test_price_preview_accepts_decimal_comma_and_spaces(staff_client, inquiry, usd_rate):
    item = inquiry.items.first()
    url = reverse("manager:price_preview", kwargs={"item_pk": item.pk})
    response = staff_client.post(
        url, _quote_data(item, cost="100,0", shipping_cost="50 000", shipping_price="60 000", markup_percent="20,0")
    )
    assert response.context["sale_price"] == 1_500_000
    assert response.context["shipping"].cost == 50_000
    assert response.context["shipping"].price == 60_000
    response = staff_client.post(url, _quote_data(item, sale_price="1 600 000"))
    assert response.context["sale_price"] == 1_600_000
    assert response.context["overridden"]
    assert response.context["rate_date"] == timezone.localdate()


def test_price_preview_shows_field_errors(staff_client, inquiry, usd_rate):
    item = inquiry.items.first()
    url = reverse("manager:price_preview", kwargs={"item_pk": item.pk})
    response = staff_client.post(url, _quote_data(item, sale_price="1.6 mln"))
    assert response.context["field_errors"]
    assert "calc" not in response.context  # xato yashirilmaydi, hisoblangan narx ko'rsatilmaydi


def test_quote_add_error_keeps_entered_data(staff_client, inquiry, usd_rate):
    item = inquiry.items.first()
    response = staff_client.post(
        reverse("manager:quote_add", kwargs={"item_pk": item.pk}),
        _quote_data(item, cost="", brand_name="Brembo", part_number="P85020", note="Tez yetkaziladi"),
    )
    assert response.status_code == 200
    content = response.content.decode()
    assert 'value="Brembo"' in content and 'value="P85020"' in content and "Tez yetkaziladi" in content
    assert Quote.objects.count() == 0


def test_quote_saved_with_decimal_comma_equals_preview(staff_client, inquiry, usd_rate):
    item = inquiry.items.first()
    data = _quote_data(item, cost="100,5", markup_percent="12,5")
    preview = staff_client.post(reverse("manager:price_preview", kwargs={"item_pk": item.pk}), data)
    staff_client.post(reverse("manager:quote_add", kwargs={"item_pk": item.pk}), data)
    quote = Quote.objects.get()
    assert quote.cost == Decimal("100.5")
    assert quote.sale_price == preview.context["sale_price"]


def test_quote_valid_until_not_in_past(staff_client, inquiry, usd_rate):
    item = inquiry.items.first()
    staff_client.post(reverse("manager:quote_add", kwargs={"item_pk": item.pk}),
                      _quote_data(item, valid_until=(timezone.localdate() - dt.timedelta(days=1)).isoformat()))
    assert Quote.objects.count() == 0


def test_edit_form_marks_markup_manual(staff_client, quoted_inquiry):
    quote = Quote.objects.filter(item__inquiry=quoted_inquiry).first()
    content = staff_client.get(reverse("manager:quote_edit", kwargs={"pk": quote.pk})).content.decode()
    assert "data-manual" in content


# --- Kurslar ------------------------------------------------------------------------------------------


def test_latest_rate_ignores_future_dates(db):
    today = timezone.localdate()
    CurrencyRate.objects.create(date=today, currency="USD", rate="12500")
    CurrencyRate.objects.create(date=today + dt.timedelta(days=400), currency="USD", rate="12700.5")
    assert CurrencyRate.latest("USD") == Decimal("12500")


def test_rate_form_rejects_future_and_accepts_comma(staff_client):
    url = reverse("manager:rates")
    staff_client.post(url, {"date": (timezone.localdate() + dt.timedelta(days=1)).isoformat(),
                            "currency": "USD", "rate": "12700"})
    assert not CurrencyRate.objects.exists()
    staff_client.post(url, {"date": timezone.localdate().isoformat(), "currency": "USD", "rate": "12 700,50"})
    assert CurrencyRate.objects.get().rate == Decimal("12700.50")


def test_rate_delete(staff_client, usd_rate):
    staff_client.post(reverse("manager:rate_delete", kwargs={"pk": usd_rate.pk}))
    assert not CurrencyRate.objects.exists()


def test_dashboard_missing_rate_per_used_currency(staff_client, usd_rate):
    Supplier.objects.create(name="Dubai", country="AE", currency="AED")
    response = staff_client.get(reverse("manager:dashboard"))
    assert response.context["missing_rates"] == ["AED"]  # USD bugun bor, AED yo'q


# --- Narxlarni yuborish -----------------------------------------------------------------------------------


def test_send_prices_warns_when_customer_unreachable(staff_client, quoted_inquiry):
    response = staff_client.post(reverse("manager:inquiry_send", kwargs={"pk": quoted_inquiry.pk}), follow=True)
    warnings = _warnings(response)
    assert len(warnings) == 1 and quoted_inquiry.token in warnings[0]  # havola nusxa olish uchun xabarda


def test_send_prices_success_when_customer_has_telegram(staff_client, quoted_inquiry):
    quoted_inquiry.customer.telegram_id = 555
    quoted_inquiry.customer.save(update_fields=["telegram_id"])
    response = staff_client.post(reverse("manager:inquiry_send", kwargs={"pk": quoted_inquiry.pk}), follow=True)
    assert _warnings(response) == []


def test_send_prices_with_sms_enabled(staff_client, quoted_inquiry):
    settings = BusinessSettings.get()
    settings.sms_notifications_enabled = True
    settings.save()
    response = staff_client.post(reverse("manager:inquiry_send", kwargs={"pk": quoted_inquiry.pk}), follow=True)
    assert _warnings(response) == []  # mijoz telefoni O'zbekiston raqami — SMS boradi


def test_send_prices_all_expired(staff_client, quoted_inquiry):
    Quote.objects.update(valid_until=timezone.localdate() - dt.timedelta(days=1))
    Inquiry.objects.filter(pk=quoted_inquiry.pk).update(status=Inquiry.Status.IN_REVIEW)
    staff_client.post(reverse("manager:inquiry_send", kwargs={"pk": quoted_inquiry.pk}))
    quoted_inquiry.refresh_from_db()
    assert quoted_inquiry.status == Inquiry.Status.IN_REVIEW


def test_needs_info_warns_when_unreachable(staff_client, inquiry):
    response = staff_client.post(reverse("manager:inquiry_status", kwargs={"pk": inquiry.pk}),
                                 {"status": "needs_info", "message": "VIN yuboring"}, follow=True)
    assert len(_warnings(response)) == 1


# --- To'lovlar (view) ----------------------------------------------------------------------------------------


def _pay(client, order, **data):
    payload = {"kind": "advance", "method": "cash", "amount": "1000", "paid_at": timezone.localdate().isoformat()}
    payload.update(data)
    return client.post(reverse("manager:order_payment", kwargs={"pk": order.pk}), payload, follow=True)


def test_payment_view_rules(staff_client, quoted_inquiry, manager_user):
    order = _order(quoted_inquiry)  # jami 10 200 000
    _pay(staff_client, order, amount="102 000 000")
    assert not order.payments.exists()  # ortiqcha to'lov — tasdiqsiz rad
    _pay(staff_client, order, amount="1000", paid_at=(timezone.localdate() + dt.timedelta(days=3)).isoformat())
    assert not order.payments.exists()  # kelajak sanasi
    _pay(staff_client, order, amount="10 300 000", allow_overpayment="on")
    assert order.payments.get().amount == 10_300_000


def test_payment_while_awaiting_is_advance(staff_client, quoted_inquiry):
    order = _order(quoted_inquiry)
    _pay(staff_client, order, kind="remaining", amount=str(order.advance_amount))
    assert order.payments.get().kind == Payment.Kind.ADVANCE
    response = staff_client.post(reverse("manager:order_confirm_advance", kwargs={"pk": order.pk}), {}, follow=True)
    order.refresh_from_db()
    assert order.status == Order.Status.ADVANCE_RECEIVED, _messages(response)


def test_payment_rejected_for_cancelled_order(staff_client, quoted_inquiry, manager_user):
    order = _paid_order(quoted_inquiry, manager_user)
    order_services.cancel_order(order, "voz kechdi", 0, manager_user)
    count = order.payments.count()
    _pay(staff_client, order, kind="remaining", amount="1234")
    assert order.payments.count() == count


def test_void_payment_view(staff_client, quoted_inquiry, manager_user):
    order = _order(quoted_inquiry)
    payment = order_services.record_payment(order, Payment.Kind.ADVANCE, 500_000, Payment.Method.CASH, manager_user)
    url = reverse("manager:payment_void", kwargs={"pk": payment.pk})
    staff_client.post(url, {"reason": ""})
    payment.refresh_from_db()
    assert payment.status == Payment.Status.CONFIRMED
    staff_client.post(url, {"reason": "Xato summa"})
    payment.refresh_from_db()
    assert payment.status == Payment.Status.CANCELLED
    assert order.amount_paid == 0


def test_void_advance_then_cancel_order(staff_client, quoted_inquiry, manager_user):
    """To'lov bekor qilinsa holat ortga qaytadi; sababsiz bekor qilishda bo'lim ochiq qoladi."""
    order = _paid_order(quoted_inquiry, manager_user)
    payment = order.payments.get()
    response = staff_client.post(
        reverse("manager:payment_void", kwargs={"pk": payment.pk}), {"reason": "Sinov"}, follow=True)
    order.refresh_from_db()
    assert order.status == Order.Status.AWAITING_ADVANCE
    assert any(order.get_status_display() in m for m in _messages(response))

    url = reverse("manager:order_cancel", kwargs={"pk": order.pk})
    response = staff_client.post(url, {"reason": " ", "travel_costs": "0"}, follow=True)
    order.refresh_from_db()
    assert order.status == Order.Status.AWAITING_ADVANCE
    assert response.context["cancel_open"] is True

    staff_client.post(url, {"reason": "Sinov", "travel_costs": "0", "initiated_by_customer": "on"})
    order.refresh_from_db()
    assert order.status == Order.Status.CANCELLED and order.cancellation.refund_amount == 0


def test_cancelled_order_hides_expected_dates_and_profit(staff_client, quoted_inquiry, manager_user):
    order = _paid_order(quoted_inquiry, manager_user)
    url = reverse("manager:order", kwargs={"pk": order.pk})
    listing = reverse("manager:order_list") + "?status=all"
    expected = f"{order.expected_from:%d.%m.%Y} – {order.expected_to:%d.%m.%Y}"
    html = staff_client.get(url).content.decode()
    assert expected in html and "Foyda" in html
    assert expected in staff_client.get(listing).content.decode()

    order_services.cancel_order(order, "voz kechdi", 0, manager_user)
    html = staff_client.get(url).content.decode()
    assert expected not in html and "Foyda" not in html
    assert expected not in staff_client.get(listing).content.decode()


def test_confirm_advance_view_rejects_future_date_and_zero_payment(staff_client, quoted_inquiry):
    order = _order(quoted_inquiry)
    url = reverse("manager:order_confirm_advance", kwargs={"pk": order.pk})
    staff_client.post(url, {"allow_partial": "on"})
    order.refresh_from_db()
    assert order.status == Order.Status.AWAITING_ADVANCE  # to'lov yo'q
    _pay(staff_client, order, amount=str(order.advance_amount))
    staff_client.post(url, {"paid_on": (timezone.localdate() + dt.timedelta(days=60)).isoformat()})
    order.refresh_from_db()
    assert order.status == Order.Status.AWAITING_ADVANCE


def test_cancel_refund_double_post(staff_client, quoted_inquiry, manager_user):
    order = _paid_order(quoted_inquiry, manager_user)
    order_services.cancel_order(order, "voz kechdi", 0, manager_user)
    url = reverse("manager:order_cancel_refunded", kwargs={"pk": order.pk})
    staff_client.post(url, {"method": "cash"})
    staff_client.post(url, {"method": "cash"})
    assert order.payments.filter(kind=Payment.Kind.REFUND).count() == 1


def test_return_refund_double_post(staff_client, quoted_inquiry, manager_user):
    order = _completed_order(quoted_inquiry, manager_user)
    ret = order_services.create_return_request(order.items.first(), 1, "defect", by_manager=True)
    order_services.decide_return(ret, True, user=manager_user)
    url = reverse("manager:return_refunded", kwargs={"pk": ret.pk})
    staff_client.post(url, {"method": "cash"})
    staff_client.post(url, {"method": "cash"})
    assert order.payments.filter(kind=Payment.Kind.REFUND).count() == 1


# --- Boshqa ---------------------------------------------------------------------------------------------


def test_shipment_rejected_for_cancelled_order(staff_client, quoted_inquiry, manager_user):
    order = _paid_order(quoted_inquiry, manager_user)
    order_services.cancel_order(order, "voz kechdi", 0, manager_user)
    staff_client.post(reverse("manager:order_shipment", kwargs={"pk": order.pk}), {
        "method": "taxi", "sent_at": timezone.localtime().strftime("%Y-%m-%dT%H:%M"),
    })
    assert not Shipment.objects.exists()


def test_cancel_preview_without_reason(staff_client, quoted_inquiry, manager_user):
    order = _paid_order(quoted_inquiry, manager_user)
    response = staff_client.post(reverse("manager:order_cancel_preview", kwargs={"pk": order.pk}),
                                 {"travel_costs": "500 000", "initiated_by_customer": "on"})
    assert response.context["calc"].travel_costs == 500_000
    content = staff_client.get(reverse("manager:order", kwargs={"pk": order.pk})).content.decode()
    assert 'class="disclosure-body stack cancel-form" novalidate' in content  # HTMX brauzer tekshiruvi bilan preview'ni to'xtatmaydi


def test_admin_link_only_for_admin(client, quoted_inquiry, manager_user, admin_user_obj):
    order = _completed_order(quoted_inquiry, manager_user)
    item = order.items.first()
    part = order_services.add_item_to_catalog(item, show_in_catalog=False)
    admin_url = reverse("admin:catalog_part_change", args=[part.pk])
    client.force_login(manager_user)
    assert admin_url not in client.get(reverse("manager:order", kwargs={"pk": order.pk})).content.decode()
    client.force_login(admin_user_obj)
    assert admin_url in client.get(reverse("manager:order", kwargs={"pk": order.pk})).content.decode()


def test_add_to_catalog_with_missing_brand(staff_client, quoted_inquiry, manager_user):
    order = _completed_order(quoted_inquiry, manager_user)
    item = order.items.first()
    OrderItem.objects.filter(pk=item.pk).update(brand_name="", part_number="")
    url = reverse("manager:item_to_catalog", kwargs={"pk": item.pk})
    staff_client.post(url)
    assert not Part.objects.exists()
    staff_client.post(url, {"brand_name": "Toyota", "part_number": "48510-60320"})
    part = Part.objects.get()
    assert part.number_clean == "4851060320"
    item.refresh_from_db()
    assert item.brand_name == "Toyota" and item.part == part


def test_holidays_past_visible_and_deletable(staff_client):
    old = Holiday.objects.create(date=dt.date(1990, 1, 1), name="Eski")
    response = staff_client.get(reverse("manager:holidays") + "?year=all")
    assert old in list(response.context["past"])
    assert 1990 in response.context["years"]
    staff_client.post(reverse("manager:holiday_delete", kwargs={"pk": old.pk}), {"year": "all"})
    assert not Holiday.objects.filter(pk=old.pk).exists()


def test_holiday_warns_about_open_orders(staff_client, quoted_inquiry, manager_user):
    order = _paid_order(quoted_inquiry, manager_user)
    day = order.expected_from + dt.timedelta(days=1)
    response = staff_client.post(reverse("manager:holidays"), {"date": day.isoformat(), "name": "Yangi"}, follow=True)
    assert len(_warnings(response)) == 1


def test_business_settings_cross_validation():
    settings = BusinessSettings.get()
    settings.advance_percent_low = 60
    settings.advance_percent_high = 50
    settings.lead_time_min_days = 30
    settings.lead_time_max_days = 10
    settings.advance_threshold = -1
    with pytest.raises(ValidationError) as exc:
        settings.full_clean()
    assert {"advance_percent_high", "lead_time_max_days", "advance_threshold"} <= set(exc.value.message_dict)


def test_order_admin_cannot_delete():
    from django.contrib.admin.sites import site

    assert site._registry[Order].has_delete_permission(None) is False
    assert site._registry[Payment].has_delete_permission(None) is False


# --- Kirish urinishlari cheklovi ----------------------------------------------------------------------------


def test_login_throttled(client, manager_user):
    url = reverse("manager:login")
    for _ in range(5):
        response = client.post(url, {"username": "menejer", "password": "noto'g'ri"})
        assert response.status_code == 200
    response = client.post(url, {"username": "menejer", "password": "Parol-12345"})
    assert response.status_code == 429  # to'g'ri parol ham bloklash davomida qabul qilinmaydi
    assert "_auth_user_id" not in client.session


def test_login_success_resets_counter(client, manager_user):
    url = reverse("manager:login")
    for _ in range(3):
        client.post(url, {"username": "menejer", "password": "xato"})
    response = client.post(url, {"username": "menejer", "password": "Parol-12345"})
    assert response.status_code == 302


def test_item_quantity_can_be_fixed(staff_client, inquiry):
    item = inquiry.items.first()
    url = reverse("manager:item_quantity", kwargs={"pk": item.pk})
    staff_client.post(url, {"quantity": "0"})
    item.refresh_from_db()
    assert item.quantity == 2
    staff_client.post(url, {"quantity": "5"})
    item.refresh_from_db()
    assert item.quantity == 5
