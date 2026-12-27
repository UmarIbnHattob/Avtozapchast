import pytest
from django.urls import reverse
from django.utils import translation

from apps.customers.middleware import SESSION_KEY
from apps.customers.models import Customer, GarageVehicle
from apps.inquiries.models import Inquiry
from apps.orders.models import Order
from conftest import add_quote, make_png

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _default_language():
    translation.activate("uz")
    yield
    translation.activate("uz")


def management(total=1, initial=1):
    return {
        "items-TOTAL_FORMS": str(total),
        "items-INITIAL_FORMS": str(initial),
        "items-MIN_NUM_FORMS": "1",
        "items-MAX_NUM_FORMS": "20",
    }


def wizard_data(region, **overrides):
    data = {
        "vin": "jtmhv05j6 04123456",
        "customer_name": "Bobur",
        "phone": "90 111 22 33",
        "region": str(region.pk),
        "contact_method": "telegram",
        "customer_type": "driver",
        "consent": "on",
        "website": "",
        **management(2),
        "items-0-name": "Amortizator",
        "items-0-part_number": "48510-60320",
        "items-0-quantity": "2",
        "items-0-note": "old",
        "items-1-name": "",
        "items-1-quantity": "1",
    }
    data.update(overrides)
    return data


def test_create_page_renders(client):
    response = client.get(reverse("inquiries:create"))
    assert response.status_code == 200
    html = response.content.decode()
    assert "data-wizard" in html
    assert 'name="items-0-name"' in html
    assert 'id="item-template"' in html


def test_wizard_happy_path(client, region):
    response = client.post(reverse("inquiries:create"), wizard_data(region))
    inquiry = Inquiry.objects.get()
    assert response.status_code == 302
    assert response["Location"] == inquiry.get_public_url() + "?new=1"
    assert inquiry.vin == "JTMHV05J604123456"
    assert inquiry.channel == "site"
    assert inquiry.region == region
    assert inquiry.contact_method == "telegram"
    assert inquiry.language == "uz"
    items = list(inquiry.items.all())
    assert len(items) == 1
    assert items[0].quantity == 2 and items[0].part_number == "48510-60320"
    customer = inquiry.customer
    assert customer.phone == "+998901112233"
    assert customer.name == "Bobur"
    assert customer.consent_at is not None


def test_wizard_with_files_and_model(client, region, make_model):
    make, model = make_model
    data = wizard_data(
        region,
        vin="",
        make=str(make.pk),
        model=str(model.pk),
        year="2015",
        engine="1VD",
        registration_photo=make_png("tex.png"),
        **{"items-0-photo": make_png("old.png")},
    )
    response = client.post("/ru" + reverse("inquiries:create"), data)
    assert response.status_code == 302
    inquiry = Inquiry.objects.get()
    assert inquiry.model == model and inquiry.make == make and inquiry.year == 2015
    assert inquiry.registration_photo.name.startswith("registration/")
    assert inquiry.items.get().photo.name.startswith("items/")
    assert inquiry.language == "ru"
    assert inquiry.vehicle_type == model.vehicle_type


def test_wizard_vehicle_text_is_enough(client, region):
    response = client.post(reverse("inquiries:create"), wizard_data(region, vin="", vehicle_text="Hino 500"))
    assert response.status_code == 302
    assert Inquiry.objects.get().vehicle_text == "Hino 500"


def test_wizard_requires_vehicle_info(client, region):
    response = client.post(reverse("inquiries:create"), wizard_data(region, vin=""))
    assert response.status_code == 400
    assert not Inquiry.objects.exists()
    assert response.context["form"].non_field_errors()


def test_wizard_invalid_vin(client, region):
    response = client.post(reverse("inquiries:create"), wizard_data(region, vin="AB"))
    assert response.status_code == 400
    assert "vin" in response.context["form"].errors


def test_wizard_invalid_phone(client, region):
    response = client.post(reverse("inquiries:create"), wizard_data(region, phone="12345"))
    assert response.status_code == 400
    assert "phone" in response.context["form"].errors
    assert not Inquiry.objects.exists()


def test_wizard_requires_consent(client, region):
    data = wizard_data(region)
    data.pop("consent")
    response = client.post(reverse("inquiries:create"), data)
    assert response.status_code == 400
    assert "consent" in response.context["form"].errors


def test_wizard_requires_a_part(client, region):
    response = client.post(reverse("inquiries:create"), wizard_data(region, **{"items-0-name": ""}))
    assert response.status_code == 400
    assert not Inquiry.objects.exists()


def test_wizard_workshop_requires_name(client, region):
    response = client.post(reverse("inquiries:create"), wizard_data(region, customer_type="workshop"))
    assert response.status_code == 400
    assert "workshop_name" in response.context["form"].errors


def test_wizard_model_must_match_make(client, region, make_model):
    from apps.vehicles.models import Make

    _make, model = make_model
    other = Make.objects.create(name="Nissan")
    response = client.post(
        reverse("inquiries:create"), wizard_data(region, vin="", make=str(other.pk), model=str(model.pk))
    )
    assert response.status_code == 400


def test_wizard_honeypot(client, region):
    response = client.post(reverse("inquiries:create"), wizard_data(region, website="http://spam"))
    assert response.status_code == 400
    assert not Inquiry.objects.exists()


def test_wizard_rate_limit(client, region):
    from apps.inquiries import views

    for _ in range(views.INQUIRY_RATE_LIMIT):
        assert client.post(reverse("inquiries:create"), wizard_data(region)).status_code == 302
    response = client.post(reverse("inquiries:create"), wizard_data(region))
    assert response.status_code == 429
    assert Inquiry.objects.count() == views.INQUIRY_RATE_LIMIT


def test_prefill_from_get(client, catalog_part, make_model):
    make, model = make_model
    response = client.get(
        reverse("inquiries:create"), {"vin": "abc12345", "name": "Fara", "number": "81110-60K00"}
    )
    form, formset = response.context["form"], response.context["formset"]
    assert form.initial["vin"] == "ABC12345"
    assert formset.forms[0].initial["name"] == "Fara"
    assert formset.forms[0].initial["part_number"] == "81110-60K00"

    response = client.get(reverse("inquiries:create"), {"part": catalog_part.pk, "make": make.pk, "model": model.pk})
    formset = response.context["formset"]
    assert formset.forms[0].initial["name"] == catalog_part.name
    assert formset.forms[0].initial["part_number"] == catalog_part.number
    assert response.context["form"].initial["model"] == model.pk
    assert 'value="81110' not in response.content.decode()


def test_prefill_for_logged_in_customer(client, customer):
    session = client.session
    session[SESSION_KEY] = customer.pk
    session.save()
    response = client.get(reverse("inquiries:create"))
    initial = response.context["form"].initial
    assert initial["phone"] == customer.phone
    assert initial["customer_name"] == customer.name
    assert initial["region"] == customer.region_id


def test_logged_in_customer_is_used_and_garage_saved(client, customer, region, make_model):
    make, model = make_model
    session = client.session
    session[SESSION_KEY] = customer.pk
    session.save()
    data = wizard_data(region, phone="+998 97 000 00 01", make=str(make.pk), model=str(model.pk), save_to_garage="on")
    response = client.post(reverse("inquiries:create"), data)
    assert response.status_code == 302
    inquiry = Inquiry.objects.get()
    assert inquiry.customer == customer
    assert "+998970000001" in inquiry.customer_comment
    assert Customer.objects.count() == 1
    vehicle = GarageVehicle.objects.get(customer=customer)
    assert vehicle.model == model and vehicle.is_primary


def test_existing_customer_found_by_phone(client, customer, region):
    client.post(reverse("inquiries:create"), wizard_data(region, phone="+998 90 123 45 67"))
    assert Inquiry.objects.get().customer == customer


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


def test_honeypot_shows_generic_error(client, region):
    response = client.post(reverse("inquiries:create"), wizard_data(region, website="http://x"))
    assert response.status_code == 400
    form = response.context["form"]
    assert form.non_field_errors()
    assert "website" not in form.errors
    assert 'class="errorlist nonfield"' in response.content.decode()


def test_photos_dropped_warning(client, region):
    data = wizard_data(region, phone="12")
    data["items-0-photo"] = make_png()
    response = client.post(reverse("inquiries:create"), data)
    assert response.status_code == 400
    assert response.context["photos_dropped"]
    assert 'class="banner banner-warning"' in response.content.decode()
    # Matn maydonlari saqlanadi
    assert response.context["form"]["customer_name"].value() == "Bobur"
    response = client.post(reverse("inquiries:create"), wizard_data(region, phone="12"))
    assert not response.context["photos_dropped"]


def test_image_wrong_extension_single_short_error(client, region):
    from django.core.files.uploadedfile import SimpleUploadedFile

    png = make_png()
    data = wizard_data(region)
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


def test_empty_part_name_friendly_message(client, region):
    data = wizard_data(region, **{"items-0-name": "", "items-0-part_number": "", "items-0-note": "",
                                  "items-0-quantity": "1", **management(1, 0)})
    response = client.post(reverse("inquiries:create"), data)
    assert response.status_code == 400
    errors = list(response.context["formset"].non_form_errors())
    with translation.override("uz"):
        assert errors == [translation.gettext("Add at least one part.")]


def test_models_listed_without_js(client, make_model):
    """Marka tanlanmagan shaklda barcha modellar markalar bo'yicha guruhlangan (#17)."""
    make, model = make_model
    html = client.get(reverse("inquiries:create")).content.decode()
    assert f'<optgroup label="{make.name}">' in html
    assert f'value="{model.pk}"' in html


def test_wizard_model_without_make_sets_make(client, region, make_model):
    make, model = make_model
    data = wizard_data(region, vin="", model=str(model.pk))
    response = client.post(reverse("inquiries:create"), data)
    assert response.status_code == 302
    inquiry = Inquiry.objects.get()
    assert inquiry.make == make and inquiry.model == model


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
