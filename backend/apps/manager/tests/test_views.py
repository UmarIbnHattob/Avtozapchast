import datetime as dt
import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Part
from apps.core.models import Holiday
from apps.customers.models import Customer
from apps.inquiries.models import Inquiry, Quote
from apps.manager.forms import parse_parts
from apps.orders import services as order_services
from apps.orders.models import Order, OrderCancellation, Payment, ReturnRequest, Shipment
from apps.suppliers.models import CurrencyRate, Supplier
from conftest import add_quote

pytestmark = pytest.mark.django_db


# --- Yordamchilar -------------------------------------------------------------------------


@pytest.fixture
def staff_client(client, manager_user):
    client.force_login(manager_user)
    return client


def _png_bytes():
    # 1×1 PNG
    return (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4"
        b"\x89\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
    )


def _order(quoted_inquiry):
    quotes = list(Quote.objects.filter(item__inquiry=quoted_inquiry).order_by("id"))
    return order_services.create_order_from_quotes(quoted_inquiry, [quotes[0], quotes[2]])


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
    order_services.record_payment(order, Payment.Kind.REMAINING, order.balance_due, Payment.Method.CASH, user)
    order_services.change_status(order, Order.Status.COMPLETED, user)
    order.refresh_from_db()
    return order


# --- Kirish huquqi ------------------------------------------------------------------------


PROTECTED = [
    ("manager:dashboard", {}),
    ("manager:inquiry_list", {}),
    ("manager:inquiry_add", {}),
    ("manager:order_list", {}),
    ("manager:holidays", {}),
    ("manager:rates", {}),
    ("manager:more", {}),
]


@pytest.mark.parametrize("name,kwargs", PROTECTED)
def test_anonymous_redirected_to_login(client, name, kwargs):
    response = client.get(reverse(name, kwargs=kwargs))
    assert response.status_code == 302
    assert response.url.startswith(reverse("manager:login"))


def test_non_staff_user_redirected(client, django_user_model):
    user = django_user_model.objects.create_user(username="oddiy", password="Parol-12345", is_staff=False)
    client.force_login(user)
    response = client.get(reverse("manager:dashboard"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("manager:login"))
    # kirish sahifasi qayta yo'naltirish halqasiga tushmaydi
    assert client.get(reverse("manager:login")).status_code == 200


def test_inactive_staff_cannot_login(client, django_user_model):
    django_user_model.objects.create_user(username="eski", password="Parol-12345", is_staff=True, is_active=False)
    response = client.post(reverse("manager:login"), {"username": "eski", "password": "Parol-12345"})
    assert response.status_code == 200
    assert "_auth_user_id" not in client.session


def test_customer_session_has_no_access(client, customer):
    # Mijoz (Customer) Django foydalanuvchisi emas — sessiyada mijoz bo'lsa ham panelga kira olmaydi
    session = client.session
    session["customer_id"] = customer.pk
    session.save()
    response = client.get(reverse("manager:dashboard"))
    assert response.status_code == 302


def test_staff_access_ok(staff_client):
    for name, kwargs in PROTECTED:
        assert staff_client.get(reverse(name, kwargs=kwargs)).status_code == 200, name


def test_login_and_logout(client, manager_user):
    response = client.get(reverse("manager:login"))
    assert response.status_code == 200
    response = client.post(reverse("manager:login"), {"username": "menejer", "password": "noto'g'ri"})
    assert response.status_code == 200
    assert "_auth_user_id" not in client.session
    response = client.post(
        reverse("manager:login"), {"username": "menejer", "password": "Parol-12345", "next": reverse("manager:rates")}
    )
    assert response.status_code == 302
    assert response.url == reverse("manager:rates")
    assert client.get(reverse("manager:dashboard")).status_code == 200
    # Tashqi saytga yo'naltirish taqiqlangan
    client.logout()
    response = client.post(
        reverse("manager:login"), {"username": "menejer", "password": "Parol-12345", "next": "https://evil.com/"}
    )
    assert response.url == reverse("manager:dashboard")
    assert client.get(reverse("manager:logout")).status_code == 405
    response = client.post(reverse("manager:logout"))
    assert response.status_code == 302
    assert client.get(reverse("manager:dashboard")).status_code == 302


def test_non_staff_login_rejected(client, django_user_model):
    django_user_model.objects.create_user(username="oddiy", password="Parol-12345", is_staff=False)
    response = client.post(reverse("manager:login"), {"username": "oddiy", "password": "Parol-12345"})
    assert response.status_code == 200
    assert "_auth_user_id" not in client.session


def test_admin_links_only_for_admin(client, manager_user, admin_user_obj):
    client.force_login(manager_user)
    assert "/admin/" not in client.get(reverse("manager:more")).content.decode()
    client.force_login(admin_user_obj)
    assert "/admin/" in client.get(reverse("manager:more")).content.decode()


# --- Shaxsiy fayllar ----------------------------------------------------------------------


def test_private_file_view(client, inquiry, manager_user, django_user_model):
    inquiry.registration_photo = SimpleUploadedFile("pasport.png", _png_bytes(), content_type="image/png")
    inquiry.save()
    url = reverse("manager:private_file", kwargs={"kind": "registration", "pk": inquiry.pk})
    # anonim
    assert client.get(url).status_code == 302
    # xodim emas
    user = django_user_model.objects.create_user(username="oddiy", password="Parol-12345")
    client.force_login(user)
    assert client.get(url).status_code == 302
    # xodim
    client.force_login(manager_user)
    response = client.get(url)
    assert response.status_code == 200
    assert response["Content-Type"] == "image/png"
    assert b"".join(response.streaming_content) == _png_bytes()
    assert "private" in response["Cache-Control"]
    # noma'lum tur va bo'sh maydon
    assert client.get(reverse("manager:private_file", kwargs={"kind": "etc", "pk": inquiry.pk})).status_code == 404
    item = inquiry.items.first()
    assert client.get(reverse("manager:private_file", kwargs={"kind": "item", "pk": item.pk})).status_code == 404


def test_private_file_path_traversal_blocked(staff_client, inquiry):
    Inquiry.objects.filter(pk=inquiry.pk).update(registration_photo="../../../etc/passwd")
    url = reverse("manager:private_file", kwargs={"kind": "registration", "pk": inquiry.pk})
    assert staff_client.get(url).status_code == 404


def test_item_photo_served(staff_client, inquiry):
    item = inquiry.items.first()
    item.photo = SimpleUploadedFile("eski.jpg", _png_bytes(), content_type="image/jpeg")
    item.save()
    response = staff_client.get(reverse("manager:private_file", kwargs={"kind": "item", "pk": item.pk}))
    assert response.status_code == 200
    page = staff_client.get(reverse("manager:inquiry", kwargs={"pk": inquiry.pk})).content.decode()
    assert reverse("manager:private_file", kwargs={"kind": "item", "pk": item.pk}) in page


# --- Bosh sahifa ------------------------------------------------------------------------------


def test_dashboard_counters(staff_client, inquiry, quoted_inquiry, customer):
    from apps.inquiries.services import create_inquiry

    create_inquiry(customer, [{"name": "Fara"}], channel="phone", notify=False)
    other = create_inquiry(customer, [{"name": "Oyna"}], channel="phone", notify=False)
    other.set_status(Inquiry.Status.NEEDS_INFO)
    response = staff_client.get(reverse("manager:dashboard"))
    cards = {key: count for key, _label, count, _s, _t in response.context["inquiry_cards"]}
    assert cards["new"] == 1
    assert cards["needs_info"] == 1
    assert cards["quoted"] == 1  # quoted_inquiry == inquiry
    _order(quoted_inquiry)
    response = staff_client.get(reverse("manager:dashboard"))
    orders = {key: count for key, _label, count, _t in response.context["order_cards"]}
    assert orders["awaiting"] == 1
    assert response.context["missing_rates"] == ["USD"]


def test_dashboard_rate_present(staff_client, usd_rate):
    assert staff_client.get(reverse("manager:dashboard")).context["missing_rates"] == []


# --- Tez qo'shish ----------------------------------------------------------------------------


def test_parse_parts():
    items = parse_parts("Moy filtri × 2\n\n- Amortizator | 48510-60320 x3\nSvecha 4 ta\nFara BMW X5")
    assert items[0] == {"name": "Moy filtri", "part_number": "", "quantity": 2}
    assert items[1] == {"name": "Amortizator", "part_number": "48510-60320", "quantity": 3}
    assert items[2]["quantity"] == 4
    assert items[3] == {"name": "Fara BMW X5", "part_number": "", "quantity": 1}


def test_quick_add_phone(staff_client, manager_user, region):
    response = staff_client.post(reverse("manager:inquiry_add"), {
        "channel": "phone",
        "phone": "90 123 45 67",
        "name": "Bobur",
        "region": region.pk,
        "vin": "jtmhv05j604123456",
        "vehicle_text": "Toyota LC 200",
        "parts": "Moy filtri × 2\nAmortizator",
        "comment": "Tez kerak",
    })
    inquiry = Inquiry.objects.get()
    assert response.status_code == 302
    assert response.url == reverse("manager:inquiry", kwargs={"pk": inquiry.pk})
    assert inquiry.channel == "phone"
    assert inquiry.manager == manager_user
    assert inquiry.vin == "JTMHV05J604123456"
    assert inquiry.customer.phone == "+998901234567"
    assert inquiry.customer.name == "Bobur"
    items = list(inquiry.items.all())
    assert [(i.name, i.quantity) for i in items] == [("Moy filtri", 2), ("Amortizator", 1)]


def test_quick_add_instagram_reuses_customer(staff_client):
    data = {"channel": "instagram", "username": "@avto_fan", "parts": "Oyna"}
    staff_client.post(reverse("manager:inquiry_add"), data)
    staff_client.post(reverse("manager:inquiry_add"), data)
    assert Inquiry.objects.count() == 2
    assert Customer.objects.count() == 1
    assert Customer.objects.get().instagram_username == "avto_fan"


def test_quick_add_telegram_username(staff_client):
    data = {"channel": "telegram", "username": "ali_tg", "parts": "Oyna"}
    staff_client.post(reverse("manager:inquiry_add"), data)
    staff_client.post(reverse("manager:inquiry_add"), data)
    assert Customer.objects.count() == 1
    assert Customer.objects.get().telegram_username == "ali_tg"


def test_quick_add_validation(staff_client):
    response = staff_client.post(reverse("manager:inquiry_add"), {"channel": "phone", "parts": ""})
    assert response.status_code == 200
    assert Inquiry.objects.count() == 0
    assert response.context["form"].errors
    # telefon kanali uchun telefon majburiy
    response = staff_client.post(reverse("manager:inquiry_add"), {"channel": "phone", "username": "x", "parts": "A"})
    assert "phone" in response.context["form"].errors
    response = staff_client.post(reverse("manager:inquiry_add"), {"channel": "phone", "phone": "123", "parts": "A"})
    assert "phone" in response.context["form"].errors


# --- So'rovlar ro'yxati ----------------------------------------------------------------------


def test_inquiry_list_filters_and_search(staff_client, inquiry, customer):
    from apps.inquiries.services import create_inquiry

    other = create_inquiry(customer, [{"name": "Kolodka", "part_number": "04465-60320"}], channel="instagram",
                           notify=False)
    closed = create_inquiry(customer, [{"name": "Oyna"}], channel="phone", notify=False)
    closed.set_status(Inquiry.Status.NOT_FOUND)
    url = reverse("manager:inquiry_list")

    def numbers(params):
        return [i.number for i in staff_client.get(url, params).context["page"]]

    assert set(numbers({})) == {inquiry.number, other.number}  # standart: ochiq so'rovlar
    assert numbers({"status": "not_found"}) == [closed.number]
    assert numbers({"status": "all"})[-1] == closed.number  # yopilganlar oxirida
    assert numbers({"channel": "instagram"}) == [other.number]
    assert numbers({"q": "Kolodka"}) == [other.number]
    assert numbers({"q": "0446560320"}) == [other.number]
    assert numbers({"q": "04465-60320"}) == [other.number]
    assert numbers({"q": "JTMHV05J"}) == [inquiry.number]
    assert set(numbers({"q": "90 123 45 67", "status": "all"})) == {inquiry.number, other.number, closed.number}
    assert numbers({"q": inquiry.number}) == [inquiry.number]
    assert numbers({"q": "Alisher", "status": "all", "channel": "phone"}) == [closed.number]
    assert numbers({"status": "mine"}) == []


def test_inquiry_list_query_count(staff_client, customer, django_assert_max_num_queries):
    from apps.inquiries.services import create_inquiry

    for n in range(15):
        create_inquiry(customer, [{"name": f"Qism {n}"}, {"name": "B"}], channel="site", notify=False)
    with django_assert_max_num_queries(12):
        staff_client.get(reverse("manager:inquiry_list"))


# --- So'rov sahifasi va holatlar ------------------------------------------------------------


def test_inquiry_detail_shows_internal_fields(staff_client, quoted_inquiry):
    response = staff_client.get(reverse("manager:inquiry", kwargs={"pk": quoted_inquiry.pk}))
    content = response.content.decode()
    assert response.status_code == 200
    assert quoted_inquiry.vin in content
    assert "tel:+998901234567" in content
    assert "12500" in content  # kurs


def test_status_actions(staff_client, inquiry, manager_user, django_capture_on_commit_callbacks):
    url = reverse("manager:inquiry_status", kwargs={"pk": inquiry.pk})
    staff_client.post(url, {"status": "in_review"})
    inquiry.refresh_from_db()
    assert inquiry.status == Inquiry.Status.IN_REVIEW
    assert inquiry.manager == manager_user

    # aniqlik kerak — xabarsiz bo'lmaydi
    staff_client.post(url, {"status": "needs_info", "message": ""})
    inquiry.refresh_from_db()
    assert inquiry.status == Inquiry.Status.IN_REVIEW
    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        staff_client.post(url, {"status": "needs_info", "message": "VIN yuboring"})
    inquiry.refresh_from_db()
    assert inquiry.status == Inquiry.Status.NEEDS_INFO
    assert inquiry.clarification_message == "VIN yuboring"
    assert callbacks  # mijozga xabar navbatga qo'yildi

    staff_client.post(url, {"status": "rejected", "reason": "price", "message": "Qimmat"})
    inquiry.refresh_from_db()
    assert inquiry.status == Inquiry.Status.REJECTED
    assert inquiry.reject_reason == "price"
    assert inquiry.reject_note == "Qimmat"

    staff_client.post(url, {"status": "not_found"})
    inquiry.refresh_from_db()
    assert inquiry.status == Inquiry.Status.NOT_FOUND

    # qo'lda "narx yuborildi" qo'yib bo'lmaydi
    response = staff_client.post(url, {"status": "quoted"})
    assert response.status_code == 302
    inquiry.refresh_from_db()
    assert inquiry.status == Inquiry.Status.NOT_FOUND


def test_status_get_not_allowed(staff_client, inquiry):
    assert staff_client.get(reverse("manager:inquiry_status", kwargs={"pk": inquiry.pk})).status_code == 405


def test_assign_and_note(staff_client, inquiry, manager_user):
    staff_client.post(reverse("manager:inquiry_assign", kwargs={"pk": inquiry.pk}))
    staff_client.post(reverse("manager:inquiry_note", kwargs={"pk": inquiry.pk}), {"manager_note": "Dubaydan"})
    inquiry.refresh_from_db()
    assert inquiry.manager == manager_user
    assert inquiry.manager_note == "Dubaydan"


# --- Variantlar -------------------------------------------------------------------------


def _quote_data(item, **overrides):
    prefix = f"q{item.pk}"
    data = {
        "kind": "original", "brand_name": "Toyota", "part_number": "48510-60320", "supplier": "",
        "cost": "100", "currency": "USD", "markup_percent": "20", "sale_price": "",
        "shipping_method": "air", "shipping_note": "", "weight_kg": "", "shipping_cost": "", "shipping_price": "",
        "lead_time_min": "5", "lead_time_max": "21",
        "valid_until": (timezone.localdate() + dt.timedelta(days=7)).isoformat(), "note": "",
    }
    data.update(overrides)
    return {f"{prefix}-{k}": v for k, v in data.items()}


def test_price_preview(staff_client, inquiry, usd_rate):
    item = inquiry.items.first()  # soni 2
    response = staff_client.post(
        reverse("manager:price_preview", kwargs={"item_pk": item.pk}), _quote_data(item), HTTP_HX_REQUEST="true"
    )
    assert response.status_code == 200
    calc = response.context["calc"]
    # Qism narxi olib kelishsiz: 100 × 12 500 = 1 250 000; +20% = 1 500 000
    assert calc.cost_uzs == 1_250_000
    assert response.context["sale_price"] == 1_500_000
    assert response.context["unit_profit"] == 250_000
    assert response.context["line_total"] == 3_000_000
    assert response.context["advance_percent"] == 30
    assert response.context["advance_amount"] == 900_000
    # qo'lda narx
    response = staff_client.post(
        reverse("manager:price_preview", kwargs={"item_pk": item.pk}), _quote_data(item, sale_price="1400000")
    )
    assert response.context["sale_price"] == 1_400_000
    assert response.context["overridden"]
    # bo'sh tannarx
    response = staff_client.post(reverse("manager:price_preview", kwargs={"item_pk": item.pk}),
                                 _quote_data(item, cost=""))
    assert response.context["empty"]


def test_price_preview_without_rate(staff_client, inquiry):
    item = inquiry.items.first()
    response = staff_client.post(reverse("manager:price_preview", kwargs={"item_pk": item.pk}), _quote_data(item))
    assert response.context["error"]
    assert reverse("manager:rates") in response.content.decode()


def test_quote_add(staff_client, inquiry, usd_rate, manager_user):
    item = inquiry.items.first()
    supplier = Supplier.objects.create(name="Dubai Parts", country="AE", currency="USD")
    response = staff_client.post(
        reverse("manager:quote_add", kwargs={"item_pk": item.pk}), _quote_data(item, supplier=supplier.pk)
    )
    assert response.status_code == 302
    quote = Quote.objects.get()
    assert quote.sale_price == 1_500_000
    assert quote.shipping_method == Quote.ShippingMethod.AIR
    assert quote.shipping_price == 0
    assert quote.rate == 12500
    assert quote.supplier == supplier
    assert quote.created_by == manager_user
    inquiry.refresh_from_db()
    assert inquiry.status == Inquiry.Status.IN_REVIEW
    assert inquiry.manager == manager_user


def test_quote_add_markup_default_and_override_price(staff_client, inquiry, usd_rate):
    from apps.core.models import BusinessSettings

    settings = BusinessSettings.get()
    settings.default_markup_percent = 10
    settings.save()
    item = inquiry.items.first()
    staff_client.post(reverse("manager:quote_add", kwargs={"item_pk": item.pk}),
                      _quote_data(item, markup_percent="", sale_price="2000000"))
    quote = Quote.objects.get()
    assert quote.markup_percent == 10
    assert quote.sale_price == 2_000_000


def test_quote_add_without_rate(staff_client, inquiry):
    item = inquiry.items.first()
    response = staff_client.post(reverse("manager:quote_add", kwargs={"item_pk": item.pk}), _quote_data(item),
                                 follow=True)
    assert Quote.objects.count() == 0
    messages = [str(m) for m in response.context["messages"]]
    assert any("USD" in m for m in messages)


def test_quote_add_invalid(staff_client, inquiry, usd_rate):
    item = inquiry.items.first()
    staff_client.post(reverse("manager:quote_add", kwargs={"item_pk": item.pk}),
                      _quote_data(item, cost="0", lead_time_min="30"))
    assert Quote.objects.count() == 0


def test_quote_edit_and_delete(staff_client, quoted_inquiry, usd_rate):
    quote = Quote.objects.filter(item__inquiry=quoted_inquiry).first()
    url = reverse("manager:quote_edit", kwargs={"pk": quote.pk})
    assert staff_client.get(url).status_code == 200
    data = {k.replace(f"q{quote.item_id}-", "q-"): v for k, v in _quote_data(quote.item, cost="200").items()}
    response = staff_client.post(url, data)
    assert response.status_code == 302
    quote.refresh_from_db()
    assert quote.cost == 200
    assert quote.sale_price == 3_000_000  # 2 500 000 × 1.2 (olib kelish narxi alohida)
    staff_client.post(reverse("manager:quote_delete", kwargs={"pk": quote.pk}))
    assert not Quote.objects.filter(pk=quote.pk).exists()


def test_quote_locked_after_order(staff_client, quoted_inquiry):
    _order(quoted_inquiry)
    quote = Quote.objects.filter(item__inquiry=quoted_inquiry).last()
    staff_client.post(reverse("manager:quote_delete", kwargs={"pk": quote.pk}))
    assert Quote.objects.filter(pk=quote.pk).exists()
    assert staff_client.get(reverse("manager:quote_edit", kwargs={"pk": quote.pk})).status_code == 302
    item = quoted_inquiry.items.first()
    staff_client.post(reverse("manager:quote_add", kwargs={"item_pk": item.pk}), _quote_data(item))
    assert Quote.objects.filter(item__inquiry=quoted_inquiry).count() == 3


def test_send_quotes(staff_client, inquiry, manager_user):
    url = reverse("manager:inquiry_send", kwargs={"pk": inquiry.pk})
    response = staff_client.post(url, follow=True)
    inquiry.refresh_from_db()
    assert inquiry.status == Inquiry.Status.NEW  # variant yo'q
    from django.utils import translation

    with translation.override("uz"):
        expected = translation.gettext("Add at least one price option first.")
    assert any(expected in str(m) for m in response.context["messages"])
    add_quote(inquiry.items.first(), 1_000_000)
    staff_client.post(url)
    inquiry.refresh_from_db()
    assert inquiry.status == Inquiry.Status.QUOTED
    assert inquiry.manager == manager_user


# --- Buyurtmalar ---------------------------------------------------------------------


def test_order_list(staff_client, quoted_inquiry):
    order = _order(quoted_inquiry)
    url = reverse("manager:order_list")
    response = staff_client.get(url)
    page = list(response.context["page"])
    assert page == [order]
    assert page[0].due_now == order.advance_amount
    assert list(staff_client.get(url, {"status": "completed"}).context["page"]) == []
    assert list(staff_client.get(url, {"q": "Alisher"}).context["page"]) == [order]
    assert list(staff_client.get(url, {"q": "Moy filtri"}).context["page"]) == [order]


def test_order_detail_renders(staff_client, quoted_inquiry):
    order = _order(quoted_inquiry)
    response = staff_client.get(reverse("manager:order", kwargs={"pk": order.pk}))
    assert response.status_code == 200
    assert Order.Status.ADVANCE_RECEIVED not in response.context["transitions"]
    assert response.context["payment_form"].initial["amount"] == order.advance_amount
    assert response.context["profit"] == (5_000_000 - 1_250_000) * 2 + (200_000 - 1_250_000)


def test_payment_and_confirm_advance(staff_client, quoted_inquiry):
    order = _order(quoted_inquiry)
    confirm_url = reverse("manager:order_confirm_advance", kwargs={"pk": order.pk})
    # to'lovsiz tasdiqlanmaydi
    staff_client.post(confirm_url, {})
    order.refresh_from_db()
    assert order.status == Order.Status.AWAITING_ADVANCE

    today = timezone.localdate()
    response = staff_client.post(reverse("manager:order_payment", kwargs={"pk": order.pk}), {
        "kind": "advance", "method": "payme", "amount": str(order.advance_amount), "paid_at": today.isoformat(),
        "transaction_id": "TX1", "fiscal_receipt": "", "note": "",
    })
    assert response.status_code == 302
    payment = Payment.objects.get()
    assert payment.transaction_id == "TX1"
    assert order.advance_paid == order.advance_amount

    staff_client.post(confirm_url, {"paid_on": today.isoformat()})
    order.refresh_from_db()
    assert order.status == Order.Status.ADVANCE_RECEIVED
    assert order.expected_from and order.expected_to


def test_payment_invalid_amount(staff_client, quoted_inquiry):
    order = _order(quoted_inquiry)
    staff_client.post(reverse("manager:order_payment", kwargs={"pk": order.pk}), {
        "kind": "advance", "method": "cash", "amount": "0", "paid_at": timezone.localdate().isoformat(),
    })
    assert Payment.objects.count() == 0


def test_confirm_partial_advance(staff_client, quoted_inquiry, manager_user):
    order = _order(quoted_inquiry)
    order_services.record_payment(order, Payment.Kind.ADVANCE, 1_000_000, Payment.Method.CASH, manager_user)
    staff_client.post(reverse("manager:order_confirm_advance", kwargs={"pk": order.pk}), {"allow_partial": "on"})
    order.refresh_from_db()
    assert order.status == Order.Status.ADVANCE_RECEIVED


def test_delivery_fee(staff_client, quoted_inquiry, manager_user):
    order = _order(quoted_inquiry)
    url = reverse("manager:order_delivery_fee", kwargs={"pk": order.pk})
    staff_client.post(url, {"delivery_fee": "150000"})
    order.refresh_from_db()
    assert order.delivery_fee == 150_000
    assert order.total == order.goods_total + 150_000
    order_services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH)
    order_services.confirm_advance(order)
    # QA (2-tur): oldindan to'lov tasdiqlangandan keyin ham kiritiladi — jami o'zgaradi, oldindan to'lov emas
    advance = (order.advance_percent, order.advance_amount)
    staff_client.post(url, {"delivery_fee": "200000"})
    order.refresh_from_db()
    assert order.delivery_fee == 200_000
    assert order.total == order.goods_total + order.shipping_total + 200_000
    assert (order.advance_percent, order.advance_amount) == advance


def test_transitions(staff_client, quoted_inquiry, manager_user):
    order = _paid_order(quoted_inquiry, manager_user)
    url = reverse("manager:order_transition", kwargs={"pk": order.pk})
    staff_client.post(url, {"status": "ordered_abroad", "note": "Dubay"})
    order.refresh_from_db()
    assert order.status == Order.Status.ORDERED_ABROAD
    assert order.status_logs.last().note == "Dubay"
    # ruxsat etilmagan o'tish
    staff_client.post(url, {"status": "completed"})
    order.refresh_from_db()
    assert order.status == Order.Status.ORDERED_ABROAD
    staff_client.post(url, {"status": "arrived"})
    order.refresh_from_db()
    assert order.status == Order.Status.ARRIVED


def test_shipment_sets_shipped(staff_client, quoted_inquiry, manager_user):
    order = _paid_order(quoted_inquiry, manager_user)
    order_services.change_status(order, Order.Status.ORDERED_ABROAD, manager_user)
    order_services.change_status(order, Order.Status.ARRIVED, manager_user)
    response = staff_client.get(reverse("manager:order", kwargs={"pk": order.pk}))
    assert response.context["can_ship"]
    staff_client.post(reverse("manager:order_shipment", kwargs={"pk": order.pk}), {
        "method": "taxi", "carrier_name": "Akmal", "carrier_phone": "901112233", "vehicle_plate": "01A123BC",
        "sent_at": timezone.localtime().strftime("%Y-%m-%dT%H:%M"), "note": "", "set_shipped": "on",
    })
    shipment = Shipment.objects.get()
    assert shipment.carrier_phone == "+998901112233"
    order.refresh_from_db()
    assert order.status == Order.Status.SHIPPED_TO_REGION
    assert "Akmal" in order.status_logs.last().note


def test_shipment_without_status_change(staff_client, quoted_inquiry, manager_user):
    order = _paid_order(quoted_inquiry, manager_user)
    data = {"method": "courier", "sent_at": timezone.localtime().strftime("%Y-%m-%dT%H:%M"), "set_shipped": "on"}
    url = reverse("manager:order_shipment", kwargs={"pk": order.pk})
    staff_client.post(url, data)
    assert Shipment.objects.count() == 0  # qism hali kelmagan — jo'natish yozilmaydi
    for status in (Order.Status.ORDERED_ABROAD, Order.Status.ARRIVED):
        order_services.change_status(order, status, manager_user)
    staff_client.post(url, {**data, "method": "pickup"})
    order.refresh_from_db()
    assert Shipment.objects.count() == 1
    assert order.status == Order.Status.ARRIVED  # olib ketish — "viloyatga jo'natildi" qo'yilmaydi


def test_cancellation_preview_confirm_refund(staff_client, quoted_inquiry, manager_user):
    order = _paid_order(quoted_inquiry, manager_user)  # oldindan to'lov 3 060 000
    data = {"travel_costs": "500000", "reason": "Mijoz voz kechdi", "initiated_by_customer": "on"}
    response = staff_client.post(reverse("manager:order_cancel_preview", kwargs={"pk": order.pk}), data)
    calc = response.context["calc"]
    assert calc.advance_paid == 3_060_000
    assert calc.commission_amount == 2_040_000  # 10 200 000 × 20%
    assert calc.refund_amount == 520_000
    order.refresh_from_db()
    assert order.status == Order.Status.ADVANCE_RECEIVED  # preview hech narsani o'zgartirmaydi

    staff_client.post(reverse("manager:order_cancel", kwargs={"pk": order.pk}), data)
    order.refresh_from_db()
    assert order.status == Order.Status.CANCELLED
    cancellation = OrderCancellation.objects.get()
    assert cancellation.refund_amount == 520_000

    staff_client.post(reverse("manager:order_cancel_refunded", kwargs={"pk": order.pk}), {"method": "card"})
    cancellation.refresh_from_db()
    assert cancellation.refunded_at
    assert order.amount_refunded == 520_000
    # ikkinchi marta yozilmaydi
    staff_client.post(reverse("manager:order_cancel_refunded", kwargs={"pk": order.pk}), {"method": "card"})
    assert Payment.objects.filter(kind=Payment.Kind.REFUND).count() == 1


def test_cancellation_shortfall_shown(staff_client, quoted_inquiry, manager_user):
    order = _paid_order(quoted_inquiry, manager_user)
    response = staff_client.post(reverse("manager:order_cancel_preview", kwargs={"pk": order.pk}),
                                 {"travel_costs": "2000000", "reason": "x", "initiated_by_customer": "on"})
    assert response.context["calc"].shortfall == 980_000
    assert response.context["calc"].refund_amount == 0


def test_return_create_decide_refund(staff_client, quoted_inquiry, manager_user):
    order = _completed_order(quoted_inquiry, manager_user)
    item = order.items.first()  # 5 000 000 × 2
    staff_client.post(reverse("manager:return_create", kwargs={"pk": order.pk}),
                      {"item": item.pk, "quantity": "1", "reason": "defect", "description": "Taqillaydi"})
    ret = ReturnRequest.objects.get()
    assert ret.refund_amount == 5_000_000
    page = staff_client.get(reverse("manager:order", kwargs={"pk": order.pk}))
    assert page.status_code == 200
    from apps.core.utils import format_amount

    html = page.content.decode()
    # sabab tanlashda: mijoz xatosi — 5 000 000 − 2 040 000 (20% × 10 200 000)
    assert format_amount(2_960_000) in html and format_amount(2_040_000) in html

    staff_client.post(reverse("manager:return_decide", kwargs={"pk": ret.pk}),
                      {"decision": "approve", "reason": "customer_error", "note": "Mos kelmadi"})
    ret.refresh_from_db()
    assert ret.status == ReturnRequest.Status.APPROVED
    assert ret.commission_amount == 2_040_000  # 20% buyurtma tovar summasidan (10 200 000)
    assert ret.refund_amount == 2_960_000

    staff_client.post(reverse("manager:return_refunded", kwargs={"pk": ret.pk}), {"method": "cash"})
    ret.refresh_from_db()
    assert ret.status == ReturnRequest.Status.REFUNDED
    assert order.amount_refunded == 2_960_000


def test_return_reject(staff_client, quoted_inquiry, manager_user):
    order = _completed_order(quoted_inquiry, manager_user)
    ret = order_services.create_return_request(order.items.first(), 1, "defect", by_manager=True)
    staff_client.post(reverse("manager:return_decide", kwargs={"pk": ret.pk}),
                      {"decision": "reject", "reason": "defect", "note": "Ishlatilgan"})
    ret.refresh_from_db()
    assert ret.status == ReturnRequest.Status.REJECTED
    # rad etilgan qaytarish uchun pul yozilmaydi
    staff_client.post(reverse("manager:return_refunded", kwargs={"pk": ret.pk}), {"method": "cash"})
    assert not Payment.objects.filter(kind=Payment.Kind.REFUND).exists()


def test_return_too_many(staff_client, quoted_inquiry, manager_user):
    order = _completed_order(quoted_inquiry, manager_user)
    item = order.items.first()
    staff_client.post(reverse("manager:return_create", kwargs={"pk": order.pk}),
                      {"item": item.pk, "quantity": "5", "reason": "defect"})
    assert not ReturnRequest.objects.exists()


def test_add_to_catalog(staff_client, quoted_inquiry, manager_user):
    order = _paid_order(quoted_inquiry, manager_user)
    item = order.items.first()
    url = reverse("manager:item_to_catalog", kwargs={"pk": item.pk})
    staff_client.post(url)
    assert not Part.objects.exists()  # yakunlanmagan
    order = _completed_order_from(order, manager_user)
    staff_client.post(url)
    part = Part.objects.get()
    assert part.number_clean == "4851060320"
    item.refresh_from_db()
    assert item.part == part
    content = staff_client.get(reverse("manager:order", kwargs={"pk": order.pk})).content.decode()
    # Menejerga admin havolasi ko'rsatilmaydi (u yerda 403), ochiq katalog sahifasi ko'rsatiladi
    assert reverse("admin:catalog_part_change", args=[part.pk]) not in content
    assert part.get_absolute_url() in content


def _completed_order_from(order, user):
    for status in (Order.Status.ORDERED_ABROAD, Order.Status.ARRIVED, Order.Status.READY_FOR_PICKUP):
        order_services.change_status(order, status, user)
    order.refresh_from_db()
    order_services.record_payment(order, Payment.Kind.REMAINING, order.balance_due, Payment.Method.CASH, user)
    order_services.change_status(order, Order.Status.COMPLETED, user)
    order.refresh_from_db()
    return order


def test_order_note(staff_client, quoted_inquiry):
    order = _order(quoted_inquiry)
    staff_client.post(reverse("manager:order_note", kwargs={"pk": order.pk}), {"manager_note": "Ichki"})
    order.refresh_from_db()
    assert order.manager_note == "Ichki"


def test_order_detail_query_count(staff_client, quoted_inquiry, manager_user, django_assert_max_num_queries):
    order = _completed_order(quoted_inquiry, manager_user)
    for item in order.items.all():
        order_services.create_return_request(item, 1, "defect", by_manager=True)
    with django_assert_max_num_queries(40):
        assert staff_client.get(reverse("manager:order", kwargs={"pk": order.pk})).status_code == 200


# --- Bayramlar va kurslar ----------------------------------------------------------------


def test_holidays_add_delete(staff_client):
    date = timezone.localdate() + dt.timedelta(days=10)
    staff_client.post(reverse("manager:holidays"), {"date": date.isoformat(), "name": "Mustaqillik kuni"})
    holiday = Holiday.objects.get()
    assert holiday.name_uz == "Mustaqillik kuni"
    assert holiday.name_uz_cyrl == "Мустақиллик куни"
    assert holiday.name_ru == "Mustaqillik kuni"
    assert holiday.name_en == "Mustaqillik kuni"
    # takroriy sana
    staff_client.post(reverse("manager:holidays"), {"date": date.isoformat(), "name": "Boshqa"})
    assert Holiday.objects.count() == 1
    response = staff_client.get(reverse("manager:holidays"))
    assert holiday in response.context["upcoming"]
    staff_client.post(reverse("manager:holiday_delete", kwargs={"pk": holiday.pk}))
    assert not Holiday.objects.exists()


def test_rates_upsert(staff_client):
    today = timezone.localdate()
    url = reverse("manager:rates")
    staff_client.post(url, {"date": today.isoformat(), "currency": "USD", "rate": "12600"})
    staff_client.post(url, {"date": today.isoformat(), "currency": "USD", "rate": "12650.5"})
    staff_client.post(url, {"date": today.isoformat(), "currency": "AED", "rate": "3440"})
    assert CurrencyRate.objects.count() == 2
    assert CurrencyRate.latest("USD") == pytest.approx(12650.5)
    # noto'g'ri qiymat
    staff_client.post(url, {"date": today.isoformat(), "currency": "USD", "rate": "0"})
    assert CurrencyRate.latest("USD") == pytest.approx(12650.5)
    response = staff_client.get(url)
    usd = next(r for r in response.context["latest"] if r["code"] == "USD")
    assert usd["stale"] is False
