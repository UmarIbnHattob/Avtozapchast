import datetime as dt

import pytest
from django.urls import reverse
from django.utils import timezone, translation

from apps.core.models import BusinessSettings
from apps.orders.models import Order, OrderStatusLog, Payment, ReturnRequest, Shipment
from apps.orders.services import confirm_order, create_order_from_quotes
from conftest import make_png

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _default_language():
    translation.activate("uz")
    yield
    translation.activate("uz")


@pytest.fixture
def order(quoted_inquiry, region):
    items = list(quoted_inquiry.items.all())
    quotes = [items[0].quotes.get(kind="original"), items[1].quotes.get()]
    return confirm_order(create_order_from_quotes(quoted_inquiry, quotes, region=region, city="Yunusobod"))


@pytest.fixture
def completed_order(order):
    order.status = Order.Status.COMPLETED
    order.handed_over_at = timezone.localdate()
    order.save()
    return order


def test_order_page(client, order):
    biz = BusinessSettings.get()
    biz.payment_instructions = "Karta: 8600 0000 0000 0000"
    biz.save()
    response = client.get(order.get_public_url() + "?new=1")
    html = response.content.decode()
    assert response.status_code == 200
    assert order.number in html
    assert "8600 0000 0000 0000" in html
    assert "noindex" in html
    assert [s["status"] for s in response.context["timeline"] if s["current"]] == ["awaiting_advance"]
    assert reverse("orders:return", kwargs={"token": order.token}) not in html


def test_order_page_bad_token(client):
    assert client.get(reverse("orders:public", kwargs={"token": "x"})).status_code == 404


def test_order_page_shows_shipment_and_dates(client, order):
    order.status = Order.Status.SHIPPED_TO_REGION
    order.expected_from = dt.date(2027, 1, 5)
    order.expected_to = dt.date(2027, 1, 20)
    order.save()
    Shipment.objects.create(order=order, carrier_name="Akmal", carrier_phone="+998901110000", vehicle_plate="01A123BC")
    Payment.objects.create(order=order, kind=Payment.Kind.ADVANCE, amount=1_000_000)
    html = client.get(order.get_public_url()).content.decode()
    assert "Akmal" in html and "01A123BC" in html
    assert "05.01.2027" in html and "20.01.2027" in html
    assert "1\xa0000\xa0000" in html


def test_cancelled_order_page(client, order):
    from apps.orders.models import OrderCancellation

    order.status = Order.Status.CANCELLED
    order.save()
    OrderCancellation.objects.create(order=order, reason="Mijoz voz kechdi", advance_paid=3_000_000, refund_amount=500_000)
    html = client.get(order.get_public_url()).content.decode()
    assert "Mijoz voz kechdi" in html
    assert "500\xa0000" in html


def test_lookup_match(client, order):
    response = client.post(reverse("orders:lookup"), {"number": order.number.lower(), "phone": "90 123 45 67"})
    assert response.status_code == 302
    assert response["Location"] == order.get_public_url()


def test_lookup_inquiry_number(client, inquiry):
    response = client.post(reverse("orders:lookup"), {"number": inquiry.number, "phone": "+998901234567"})
    assert response.status_code == 302
    assert response["Location"] == inquiry.get_public_url()


def test_lookup_mismatch(client, order):
    response = client.post(reverse("orders:lookup"), {"number": order.number, "phone": "+998 99 999 99 99"})
    assert response.status_code == 404
    assert response.context["form"].non_field_errors()
    response = client.post(reverse("orders:lookup"), {"number": "B-2000-000001", "phone": "+998901234567"})
    assert response.status_code == 404


def test_lookup_rate_limit(client, order):
    from apps.orders import views

    for _ in range(views.LOOKUP_RATE_LIMIT):
        client.post(reverse("orders:lookup"), {"number": "X", "phone": "+998999999999"})
    response = client.post(reverse("orders:lookup"), {"number": order.number, "phone": "+998901234567"})
    assert response.status_code == 429


def test_lookup_page_get(client):
    assert client.get(reverse("orders:lookup")).status_code == 200


def test_return_not_allowed_redirects(client, order):
    response = client.get(reverse("orders:return", kwargs={"token": order.token}))
    assert response.status_code == 302
    assert response["Location"] == order.get_public_url()


def test_return_request(client, completed_order):
    page = client.get(completed_order.get_public_url()).content.decode()
    url = reverse("orders:return", kwargs={"token": completed_order.token})
    assert url in page
    item = completed_order.items.first()
    assert client.get(url).status_code == 200
    response = client.post(
        url,
        {"item": item.pk, "quantity": 1, "reason": "customer_error", "description": "Boshqa model", "photo": make_png()},
    )
    assert response.status_code == 302
    ret = ReturnRequest.objects.get()
    assert ret.order_item == item
    assert ret.commission_percent == BusinessSettings.get().return_commission_percent
    assert ret.photo.name.startswith("returns/")
    assert "Boshqa model" not in client.get(completed_order.get_public_url()).content.decode()  # tavsif ko'rsatilmaydi


def test_return_page_shows_commission_preview(client, completed_order):
    from apps.core.utils import format_amount

    url = reverse("orders:return", kwargs={"token": completed_order.token})
    html = client.get(url).content.decode()
    assert completed_order.goods_total == 10_200_000
    assert format_amount(2_040_000) in html  # 20% × umumiy tovar summasi
    assert format_amount(7_960_000) in html  # 2 dona × 5 000 000 − 2 040 000
    assert 'name="accept_no_refund"' not in html


def test_return_zero_refund_warning_then_confirm(client, completed_order):
    cheap = completed_order.items.get(price=200_000)
    url = reverse("orders:return", kwargs={"token": completed_order.token})
    data = {"item": cheap.pk, "quantity": 1, "reason": "customer_error", "description": "Boshqa model"}
    response = client.post(url, data)
    assert response.status_code == 400
    assert not ReturnRequest.objects.exists()
    assert 'name="accept_no_refund"' in response.content.decode()  # ogohlantirish va tasdiqlash belgisi
    response = client.post(url, {**data, "accept_no_refund": "on"})
    assert response.status_code == 302
    ret = ReturnRequest.objects.get()
    assert (ret.commission_amount, ret.refund_amount) == (200_000, 0)


def test_return_page_item_base_setting(client, completed_order):
    from apps.core.utils import format_amount

    biz = BusinessSettings.get()
    biz.return_commission_base = BusinessSettings.ReturnCommissionBase.ITEM
    biz.save()
    html = client.get(reverse("orders:return", kwargs={"token": completed_order.token})).content.decode()
    assert format_amount(8_000_000) in html  # 10 000 000 − 20%
    assert format_amount(2_040_000) not in html


def test_return_quantity_limit(client, completed_order):
    item = completed_order.items.first()
    url = reverse("orders:return", kwargs={"token": completed_order.token})
    response = client.post(url, {"item": item.pk, "quantity": item.quantity + 1, "reason": "defect", "description": "x"})
    assert response.status_code == 400
    assert not ReturnRequest.objects.exists()


def test_return_period_over(client, completed_order):
    completed_order.handed_over_at = timezone.localdate() - dt.timedelta(days=30)
    completed_order.save()
    response = client.get(reverse("orders:return", kwargs={"token": completed_order.token}))
    assert response.status_code == 302


def test_timeline_log(order):
    assert OrderStatusLog.objects.filter(order=order).exists()


def test_order_page_telegram_follow_link(client, order, settings):
    settings.TELEGRAM_BOT_USERNAME = "zap_test_bot"
    html = client.get(order.get_public_url()).content.decode()
    assert f"https://t.me/zap_test_bot?start=ord_{order.token}" in html
    order.customer.telegram_id = 777
    order.customer.save()
    assert "start=ord_" not in client.get(order.get_public_url()).content.decode()


def test_lookup_success_does_not_consume_limit(client, order):
    """Muvaffaqiyatli qidiruvlar hisoblanmaydi (#14)."""
    from apps.orders import views

    for _ in range(views.LOOKUP_RATE_LIMIT + 3):
        response = client.post(reverse("orders:lookup"), {"number": order.number, "phone": "+998901234567"})
        assert response.status_code == 302
    # Noto'g'ri telefon formati ham hisoblanmaydi
    for _ in range(views.LOOKUP_RATE_LIMIT + 1):
        assert client.post(reverse("orders:lookup"), {"number": order.number, "phone": "12"}).status_code == 400
    assert client.post(reverse("orders:lookup"), {"number": order.number, "phone": "+998901234567"}).status_code == 302


@pytest.mark.parametrize(
    "transform",
    [
        lambda n: n.replace("B", "В"),  # kirillcha "В"
        lambda n: n.replace("B", "в").replace("-", " "),
        lambda n: n[2:],  # prefikssiz
        lambda n: n.replace("-", ""),
    ],
)
def test_lookup_normalizes_number(client, order, transform):
    response = client.post(reverse("orders:lookup"), {"number": transform(order.number), "phone": "+998901234567"})
    assert response.status_code == 302
    assert response["Location"] == order.get_public_url()


def test_lookup_cyrillic_z_for_inquiry(client, inquiry):
    number = inquiry.number.replace("Z", "З")
    response = client.post(reverse("orders:lookup"), {"number": number, "phone": "+998901234567"})
    assert response.status_code == 302
    assert response["Location"] == inquiry.get_public_url()


def test_order_page_layout_has_no_grid_overflow_trap():
    """#3: grid elementlari min-width:0 — aks holda nowrap narxli jadval 390px ekranda sahifani gorizontal suradi.
    Haqiqiy tekshiruv brauzerda (Playwright, 320/360/390px) qilingan; bu yerda CSS qoidasi yo'qolmasligi tekshiriladi."""
    from pathlib import Path

    from django.conf import settings

    css = (Path(settings.BASE_DIR) / "static" / "css" / "site.css").read_text()
    # Buyurtma sahifasi ustunlari va kartalardagi qatorlar (dizayn 2-bosqich)
    assert ".order-main, .order-side { display: grid; gap: var(--space-4); align-content: start; min-width: 0; }" in css


def test_order_page_contact_line_hidden_without_contacts(client, order, settings):
    settings.TELEGRAM_BOT_USERNAME = ""
    biz = BusinessSettings.get()
    biz.contact_phone = ""
    biz.telegram_username = ""
    biz.save()
    html = client.get(order.get_public_url()).content.decode()
    with translation.override("uz"):
        label = translation.gettext("Questions about payment")
    assert label not in html


def test_return_photo_heic_rejected_with_short_message(client, completed_order):
    from django.core.files.uploadedfile import SimpleUploadedFile

    item = completed_order.items.first()
    response = client.post(
        reverse("orders:return", kwargs={"token": completed_order.token}),
        {
            "item": str(item.pk),
            "quantity": "1",
            "reason": "defect",
            "description": "Broken",
            "photo": SimpleUploadedFile("p.heic", b"\x00\x00\x00 ftypheic", content_type="image/heic"),
        },
    )
    assert response.status_code in (200, 400)
    errors = response.context["form"].errors["photo"]
    assert len(errors) == 1
