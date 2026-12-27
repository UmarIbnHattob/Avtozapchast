import re

import pytest
from django.urls import reverse
from django.utils import timezone, translation

from apps.customers.middleware import SESSION_KEY
from apps.customers.models import Customer
from apps.inquiries.models import Inquiry
from apps.orders.models import Order
from conftest import add_quote, make_png

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _default_language():
    translation.activate("uz")
    yield
    translation.activate("uz")


def request_data(**overrides):
    data = {
        "vehicle": "jtmhv05j6 04123456",
        "parts": "Old amortizator (48510-60320) 2 dona\n\nMoy filtri",
        "phone": "90 111 22 33",
        "customer_name": "Bobur",
        "consent": "on",
        "website": "",
    }
    data.update(overrides)
    return data


def login(client, customer):
    session = client.session
    session[SESSION_KEY] = customer.pk
    session.save()


def test_create_page_is_one_short_page(client):
    response = client.get(reverse("inquiries:create"))
    assert response.status_code == 200
    html = response.content.decode()
    form = html[html.index("data-request-form"):html.index("</form>", html.index("data-request-form"))]
    visible = form[:form.index("<details")]
    # Ko'rinib turadigan maydonlar — atigi uchta; qadam, ro'yxat (select) va majburiy viloyat yo'q
    names = [n for n in re.findall(r'<(?:input|textarea|select)[^>]* name="(\w+)"', visible) if n != "csrfmiddlewaretoken"]
    assert names == ["vehicle", "parts", "phone"]
    assert "<select" not in form and "data-step" not in form
    assert form.count('type="submit"') == 1


def test_request_happy_path(client):
    response = client.post(reverse("inquiries:create"), request_data())
    inquiry = Inquiry.objects.get()
    assert response.status_code == 302
    assert response["Location"] == inquiry.get_public_url() + "?new=1"
    assert inquiry.vin == "JTMHV05J604123456"
    assert inquiry.channel == "site"
    assert inquiry.language == "uz"
    items = [(i.name, i.part_number, i.quantity) for i in inquiry.items.order_by("pk")]
    assert items == [("Old amortizator", "48510-60320", 2), ("Moy filtri", "", 1)]
    customer = inquiry.customer
    assert customer.phone == "+998901112233"
    assert customer.name == "Bobur"
    assert customer.consent_at is not None


def test_request_with_vehicle_words_and_photos(client, make_model):
    make, model = make_model
    data = request_data(
        vehicle=f"{make.name.lower()} {model.name}, 2015 dizel", registration_photo=make_png("tex.png"), part_photo=make_png("old.png")
    )
    response = client.post("/ru" + reverse("inquiries:create"), data)
    assert response.status_code == 302
    inquiry = Inquiry.objects.get()
    assert inquiry.make == make and inquiry.model == model and inquiry.year == 2015
    assert inquiry.vehicle_type == model.vehicle_type
    assert "dizel" in inquiry.vehicle_note  # mijoz yozgan qo'shimcha so'z menejerga ham ko'rinadi
    assert inquiry.registration_photo.name.startswith("registration/")
    first, second = inquiry.items.order_by("pk")
    assert first.photo.name.startswith("items/") and not second.photo
    assert inquiry.language == "ru"


def test_unknown_vehicle_text_is_enough(client):
    response = client.post(reverse("inquiries:create"), request_data(vehicle="Hino 500"))
    assert response.status_code == 302
    inquiry = Inquiry.objects.get()
    assert inquiry.vehicle_text == "Hino 500" and inquiry.vin == "" and inquiry.vehicle_note == ""


def test_registration_photo_replaces_vehicle_text(client):
    response = client.post(reverse("inquiries:create"), request_data(vehicle="", registration_photo=make_png("tex.png")))
    assert response.status_code == 302
    assert Inquiry.objects.get().registration_photo


@pytest.mark.parametrize(
    ("field", "value"), [("vehicle", " "), ("parts", " \n "), ("phone", "12345"), ("phone", ""), ("consent", "")]
)
def test_request_required_fields(client, field, value):
    response = client.post(reverse("inquiries:create"), request_data(**{field: value}))
    assert response.status_code == 400
    assert list(response.context["form"].errors) == [field]
    assert not Inquiry.objects.exists()


def test_too_many_parts(client):
    response = client.post(reverse("inquiries:create"), request_data(parts="\n".join(f"Qism {i}" for i in range(21))))
    assert response.status_code == 400
    assert "parts" in response.context["form"].errors


def test_request_rate_limit(client):
    from apps.inquiries import views

    for _ in range(views.INQUIRY_RATE_LIMIT):
        assert client.post(reverse("inquiries:create"), request_data()).status_code == 302
    response = client.post(reverse("inquiries:create"), request_data())
    assert response.status_code == 429
    assert Inquiry.objects.count() == views.INQUIRY_RATE_LIMIT


def test_prefill_from_get(client, catalog_part, make_model):
    make, model = make_model
    url = reverse("inquiries:create")
    initial = client.get(url, {"vehicle": " Toyota  Camry 2018 ", "name": "Fara"}).context["form"].initial
    assert initial["vehicle"] == "Toyota Camry 2018" and initial["parts"] == "Fara"

    # Garaj va katalog havolalari
    params = {"vin": "abc12345", "make": make.pk, "model": model.pk, "year": 2015, "name": "Fara", "number": "81110-60K00"}
    initial = client.get(url, params).context["form"].initial
    assert initial["vehicle"] == f"{make.name} {model.name} 2015 ABC12345"
    assert initial["parts"] == "Fara (81110-60K00)"
    initial = client.get(url, {"part": catalog_part.pk}).context["form"].initial
    assert initial["parts"] == f"{catalog_part.name} {catalog_part.brand.name} ({catalog_part.number})"

    # Buzuq parametrlar xato bermaydi
    assert client.get(url, {"make": "x", "model": "9999", "part": "-", "year": "20"}).status_code == 200


def test_catalog_prefill_round_trip(client, catalog_part):
    """Katalogdan kelgan matn o'zgartirilmay yuborilsa, qism raqami alohida saqlanadi."""
    parts = client.get(reverse("inquiries:create"), {"part": catalog_part.pk}).context["form"].initial["parts"]
    client.post(reverse("inquiries:create"), request_data(parts=parts))
    assert Inquiry.objects.get().items.get().part_number == catalog_part.number


def test_logged_in_customer(client, customer):
    customer.consent_at = timezone.now()
    customer.save()
    login(client, customer)
    response = client.get(reverse("inquiries:create"))
    assert response.context["form"].initial["phone"] == customer.phone
    assert response.context["form"].initial["customer_name"] == customer.name
    assert 'name="consent"' not in response.content.decode()  # rozilik ilgari berilgan

    data = request_data(phone="+998 97 000 00 01")
    data.pop("consent")
    assert client.post(reverse("inquiries:create"), data).status_code == 302
    inquiry = Inquiry.objects.get()
    assert inquiry.customer == customer
    assert inquiry.region == customer.region
    assert "+998970000001" in inquiry.customer_comment
    assert Customer.objects.count() == 1


def test_logged_in_customer_without_consent_is_asked(client, customer):
    customer.consent_at = None
    customer.save()
    login(client, customer)
    assert 'name="consent"' in client.get(reverse("inquiries:create")).content.decode()


def test_existing_customer_found_by_phone(client, customer):
    client.post(reverse("inquiries:create"), request_data(phone="+998 90 123 45 67"))
    assert Inquiry.objects.get().customer == customer


@pytest.mark.parametrize("raw", [
    "901234567", "90 123 45 67", "+998 90 123-45-67", "998(90)1234567", "+7 916 123 45 67", "12345", "8 90 123 45 67",
    "+998 90 123 45", "+99890123456789", "abc", "+971 50 123 4567",
])
def test_phone_pattern_matches_server_rule(raw):
    """Brauzerdagi tekshiruv serverdagi normalize_phone bilan bir xil natija beradi."""
    from apps.core.utils import normalize_phone
    from apps.inquiries.forms import PHONE_PATTERN

    assert bool(re.fullmatch(PHONE_PATTERN, raw)) == bool(normalize_phone(raw))


# --- Ommaviy so'rov sahifasi -----------------------------------------------------------


def test_public_page_bad_token_404(client):
    assert client.get(reverse("inquiries:public", kwargs={"token": "nope"})).status_code == 404


def test_public_page_new_shows_telegram_link(client, inquiry, settings):
    settings.TELEGRAM_BOT_USERNAME = "zap_test_bot"
    response = client.get(inquiry.get_public_url() + "?new=1")
    html = response.content.decode()
    assert response.status_code == 200
    assert f"https://t.me/zap_test_bot?start=inq_{inquiry.token}" in html
    assert "noindex" in html
    assert inquiry.number in html


def test_public_page_no_telegram_link_when_linked(client, inquiry, settings):
    settings.TELEGRAM_BOT_USERNAME = "zap_test_bot"
    inquiry.customer.telegram_id = 555
    inquiry.customer.save()
    html = client.get(inquiry.get_public_url() + "?new=1").content.decode()
    assert "start=inq_" not in html


def test_public_page_hides_internal_data(client, quoted_inquiry):
    from apps.inquiries.models import Quote
    from apps.suppliers.models import Supplier

    supplier = Supplier.objects.create(name="SecretSupplierLLC")
    Quote.objects.update(supplier=supplier, cost=777, markup_percent=33)
    html = client.get(quoted_inquiry.get_public_url()).content.decode()
    assert "SecretSupplierLLC" not in html
    assert "5\xa0000\xa0000" in html
    assert "KYB" in html
    assert 'value="none"' in html


@pytest.mark.parametrize(("method", "icon"), [("air", "plane"), ("road", "truck"), ("rail", "train-front"), ("sea", "ship")])
def test_public_page_shipping_icon_matches_method(client, quoted_inquiry, method, icon):
    """Mijoz sahifasidagi belgi yetkazib berish usuliga mos (paneldagi bilan bir xil)."""
    from apps.inquiries.models import Quote

    Quote.objects.filter(item__inquiry=quoted_inquiry).update(shipping_method=method)
    html = client.get(quoted_inquiry.get_public_url()).content.decode()
    option = html[html.index('class="option-days"') - 900:html.index('class="option-days"')]
    assert f'#{icon}"' in option


def test_public_page_statuses(client, inquiry):
    inquiry.clarification_message = "Texpasport rasmini yuboring"
    inquiry.save()
    inquiry.set_status(Inquiry.Status.NEEDS_INFO)
    assert "Texpasport rasmini yuboring" in client.get(inquiry.get_public_url()).content.decode()
    inquiry.set_status(Inquiry.Status.NOT_FOUND)
    assert client.get(inquiry.get_public_url()).status_code == 200


def choose_data(inquiry, quotes, region_obj, **extra):
    data = {"delivery_method": "taxi", "region": str(region_obj.pk), "city": "Chilonzor", "address": "1-uy", "consent": "on"}
    for item in inquiry.items.all():
        data[f"item_{item.pk}"] = "none"
    for quote in quotes:
        data[f"item_{quote.item_id}"] = str(quote.pk)
    data.update(extra)
    return data


def test_choose_quotes_creates_order(client, quoted_inquiry, region):
    items = list(quoted_inquiry.items.all())
    analog = items[0].quotes.get(kind="analog")
    oil = items[1].quotes.get()
    response = client.post(quoted_inquiry.get_public_url(), choose_data(quoted_inquiry, [analog, oil], region))
    order = Order.objects.get()
    assert response.status_code == 302
    assert response["Location"] == order.get_public_url() + "?new=1"
    assert order.goods_total == 3_000_000 * 2 + 200_000
    assert order.city == "Chilonzor"
    quoted_inquiry.refresh_from_db()
    assert quoted_inquiry.status == Inquiry.Status.ACCEPTED
    # Qabul qilingan so'rov sahifasida buyurtma havolasi
    assert order.get_public_url() in client.get(quoted_inquiry.get_public_url()).content.decode()


def test_choose_none_is_error(client, quoted_inquiry, region):
    response = client.post(quoted_inquiry.get_public_url(), choose_data(quoted_inquiry, [], region))
    assert response.status_code == 400
    assert not Order.objects.exists()


def test_choose_requires_region_for_taxi(client, quoted_inquiry, region):
    quote = quoted_inquiry.items.first().quotes.first()
    response = client.post(quoted_inquiry.get_public_url(), choose_data(quoted_inquiry, [quote], region, region=""))
    assert response.status_code == 400
    assert not Order.objects.exists()


def test_choose_pickup_without_region(client, quoted_inquiry, region):
    quote = quoted_inquiry.items.first().quotes.first()
    response = client.post(
        quoted_inquiry.get_public_url(),
        choose_data(quoted_inquiry, [quote], region, region="", delivery_method="pickup"),
    )
    assert response.status_code == 302


def test_expired_quote_rejected(client, quoted_inquiry, region):
    item = quoted_inquiry.items.first()
    expired = add_quote(item, 1_000_000, brand="Old", valid_days=-1)
    html = client.get(quoted_inquiry.get_public_url()).content.decode()
    assert f'value="{expired.pk}" data-goods' in html
    response = client.post(quoted_inquiry.get_public_url(), choose_data(quoted_inquiry, [expired], region))
    assert response.status_code == 400
    assert not Order.objects.exists()


def test_foreign_quote_rejected(client, quoted_inquiry, region, customer):
    from apps.inquiries.services import create_inquiry

    other = create_inquiry(customer, [{"name": "X"}], channel="site", notify=False, vin="ABCDE12345")
    foreign = add_quote(other.items.get(), 10)
    data = choose_data(quoted_inquiry, [], region)
    data[f"item_{quoted_inquiry.items.first().pk}"] = str(foreign.pk)
    response = client.post(quoted_inquiry.get_public_url(), data)
    assert response.status_code == 400
    assert not Order.objects.exists()


def test_post_when_not_quoted_redirects(client, inquiry, region):
    response = client.post(inquiry.get_public_url(), {"delivery_method": "taxi", "region": region.pk})
    assert response.status_code == 302
    assert not Order.objects.exists()


# --- Tekshiruv (QA) tuzatishlari ---------------------------------------------------------


def _login(client, customer):
    session = client.session
    session[SESSION_KEY] = customer.pk
    session.save()


def test_public_page_does_not_disclose_profile_address(client, quoted_inquiry):
    """Profildagi shahar/manzil faqat so'rov egasi o'zi kirgan bo'lsa oldindan to'ldiriladi (#2)."""
    customer = quoted_inquiry.customer
    customer.city = "SecretCity"
    customer.address = "Secret street 1"
    customer.save()
    html = client.get(quoted_inquiry.get_public_url()).content.decode()
    assert "SecretCity" not in html
    assert "Secret street 1" not in html
    # Boshqa mijoz kirgan bo'lsa ham ko'rinmaydi
    other = Customer.objects.create(phone="+998909999999", name="Other")
    _login(client, other)
    html = client.get(quoted_inquiry.get_public_url()).content.decode()
    assert "Secret street 1" not in html
    # Egasi kirgan — to'ldiriladi
    _login(client, customer)
    html = client.get(quoted_inquiry.get_public_url()).content.decode()
    assert "Secret street 1" in html


def test_order_does_not_fall_back_to_profile_address(client, quoted_inquiry, region):
    customer = quoted_inquiry.customer
    customer.city = "SecretCity"
    customer.address = "Secret street 1"
    customer.save()
    item = quoted_inquiry.items.first()
    quote = item.quotes.get(kind="analog")
    data = choose_data(quoted_inquiry, [quote], region, city="", address="")
    response = client.post(quoted_inquiry.get_public_url(), data)
    assert response.status_code == 302
    order = Order.objects.get()
    assert order.city == "" and order.address == ""


def test_order_form_requires_consent(client, quoted_inquiry, region):
    """Buyurtma shaklida oferta va shaxsiy ma'lumotlarga rozilik majburiy (#8)."""
    html = client.get(quoted_inquiry.get_public_url()).content.decode()
    assert 'name="consent"' in html
    assert "/sahifa/oferta/" in html and "/sahifa/privacy/" in html
    quote = quoted_inquiry.items.first().quotes.get(kind="analog")
    data = choose_data(quoted_inquiry, [quote], region)
    data.pop("consent")
    response = client.post(quoted_inquiry.get_public_url(), data)
    assert response.status_code == 400
    assert not Order.objects.exists()
    assert response.context["delivery_form"].errors["consent"]
    # Rozilik bilan — buyurtma yaratiladi va rozilik vaqti saqlanadi
    customer = quoted_inquiry.customer
    customer.consent_at = None
    customer.save()
    response = client.post(quoted_inquiry.get_public_url(), choose_data(quoted_inquiry, [quote], region))
    assert response.status_code == 302
    customer.refresh_from_db()
    assert customer.consent_at is not None


def test_honeypot_shows_generic_error(client):
    response = client.post(reverse("inquiries:create"), request_data(website="http://x"))
    assert response.status_code == 400
    assert not Inquiry.objects.exists()
    form = response.context["form"]
    assert form.non_field_errors()
    assert "website" not in form.errors
    assert 'class="errorlist nonfield"' in response.content.decode()


def test_photos_dropped_warning(client):
    data = request_data(phone="12")
    data["part_photo"] = make_png()
    response = client.post(reverse("inquiries:create"), data)
    assert response.status_code == 400
    assert response.context["photos_dropped"]
    assert 'class="banner banner-warning"' in response.content.decode()
    # Matn maydonlari saqlanadi
    assert response.context["form"]["customer_name"].value() == "Bobur"
    response = client.post(reverse("inquiries:create"), request_data(phone="12"))
    assert not response.context["photos_dropped"]


def test_image_wrong_extension_single_short_error(client):
    from django.core.files.uploadedfile import SimpleUploadedFile

    png = make_png()
    data = request_data()
    data["registration_photo"] = SimpleUploadedFile("reg.php", png.read(), content_type="image/png")
    response = client.post(reverse("inquiries:create"), data)
    assert response.status_code == 400
    errors = response.context["form"].errors["registration_photo"]
    assert len(errors) == 1
    assert "xpm" not in errors[0] and "bmp" not in errors[0]
    # Rasm bo'lmagan fayl — o'sha qisqa xabar
    data["registration_photo"] = SimpleUploadedFile("reg.jpg", b"not an image", content_type="image/jpeg")
    response = client.post(reverse("inquiries:create"), data)
    assert len(response.context["form"].errors["registration_photo"]) == 1


def test_heic_not_advertised():
    from apps.inquiries.forms import IMAGE_ACCEPT, IMAGE_EXTENSIONS

    assert "heic" not in IMAGE_EXTENSIONS and "heif" not in IMAGE_EXTENSIONS
    assert "heic" not in IMAGE_ACCEPT


def test_contact_line_hidden_without_contacts(client, inquiry, settings):
    from apps.core.models import BusinessSettings

    settings.TELEGRAM_BOT_USERNAME = ""
    biz = BusinessSettings.get()
    biz.contact_phone = ""
    biz.telegram_username = ""
    biz.save()
    inquiry.set_status(Inquiry.Status.NEEDS_INFO)
    html = client.get(inquiry.get_public_url()).content.decode()
    with translation.override("uz"):
        label = translation.gettext("Please reply to the manager")
    assert label not in html
    settings.TELEGRAM_BOT_USERNAME = "zap_test_bot"
    html = client.get(inquiry.get_public_url()).content.decode()
    assert label in html and "https://t.me/zap_test_bot" in html
