import datetime as dt
import json

import pytest
from django.urls import reverse
from django.utils import timezone, translation

from apps.customers.middleware import SESSION_KEY
from apps.customers.models import Customer, GarageVehicle, PhoneLoginCode, TelegramLoginToken

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _default_language():
    translation.activate("uz")
    yield
    translation.activate("uz")


def login_as(client, customer):
    session = client.session
    session[SESSION_KEY] = customer.pk
    session.save()


# --- Telegram orqali kirish -------------------------------------------------------------


def test_telegram_login_flow(client, customer, settings):
    settings.TELEGRAM_BOT_USERNAME = "zap_test_bot"
    response = client.get(reverse("customers:login") + "?next=/kabinet/")
    token = response.context["tg_token"]
    assert f"https://t.me/zap_test_bot?start=login_{token.token}" in response.content.decode()
    poll_url = reverse("customers:telegram_poll", kwargs={"token": token.token})

    # Bot hali tasdiqlamagan
    response = client.get(poll_url, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert "HX-Redirect" not in response
    # Bot tasdiqladi (boshqa agent shunday qiladi)
    TelegramLoginToken.objects.filter(pk=token.pk).update(customer=customer, confirmed_at=timezone.now())
    response = client.get(poll_url, HTTP_HX_REQUEST="true")
    assert response["HX-Redirect"] == "/kabinet/"
    assert client.session[SESSION_KEY] == customer.pk
    token.refresh_from_db()
    assert token.used_at is not None
    # Qayta ishlatib bo'lmaydi
    assert client.get(poll_url, HTTP_HX_REQUEST="true").status_code == 404


def test_telegram_poll_other_session_404(client, customer, settings):
    settings.TELEGRAM_BOT_USERNAME = "zap_test_bot"
    token = TelegramLoginToken.issue()
    TelegramLoginToken.objects.filter(pk=token.pk).update(customer=customer, confirmed_at=timezone.now())
    response = client.get(reverse("customers:telegram_poll", kwargs={"token": token.token}), HTTP_HX_REQUEST="true")
    assert response.status_code == 404
    assert SESSION_KEY not in client.session


def test_telegram_token_expired(client, customer, settings):
    settings.TELEGRAM_BOT_USERNAME = "zap_test_bot"
    token = client.get(reverse("customers:login")).context["tg_token"]
    TelegramLoginToken.objects.filter(pk=token.pk).update(
        customer=customer, confirmed_at=timezone.now(), created_at=timezone.now() - dt.timedelta(hours=1)
    )
    response = client.get(reverse("customers:telegram_poll", kwargs={"token": token.token}), HTTP_HX_REQUEST="true")
    assert "HX-Redirect" not in response
    assert SESSION_KEY not in client.session


def test_no_telegram_block_without_bot(client, settings):
    settings.TELEGRAM_BOT_USERNAME = ""
    response = client.get(reverse("customers:login"))
    assert response.context["tg_token"] is None


# --- SMS kod orqali kirish ---------------------------------------------------------------


def test_sms_code_flow_debug_console(client, settings, caplog, monkeypatch):
    settings.DEBUG = True
    codes = []
    from apps.customers import views

    original = PhoneLoginCode.issue

    def fake_issue(phone):
        obj, code = original(phone)
        codes.append(code)
        return obj, code

    monkeypatch.setattr(views.PhoneLoginCode, "issue", staticmethod(fake_issue))
    response = client.post(reverse("customers:send_code"), {"phone": "93 555 44 33", "consent": "on"})
    assert response.status_code == 302
    assert client.session["login_phone"] == "+998935554433"
    # Kod noto'g'ri
    response = client.post(reverse("customers:verify_code"), {"code": "000000" if codes[0] != "000000" else "111111"})
    assert response.status_code == 400
    response = client.post(reverse("customers:verify_code"), {"code": codes[0]})
    assert response.status_code == 302
    customer = Customer.objects.get(phone="+998935554433")
    assert client.session[SESSION_KEY] == customer.pk
    assert customer.consent_at is not None


def test_sms_code_unavailable_without_provider(client, settings):
    settings.DEBUG = False
    response = client.post(reverse("customers:send_code"), {"phone": "+998935554433", "consent": "on"})
    assert response.status_code == 503
    assert not PhoneLoginCode.objects.exists()


def test_code_via_telegram_when_linked(client, customer, settings, monkeypatch):
    settings.DEBUG = False
    settings.TELEGRAM_BOT_TOKEN = "x"
    customer.telegram_id = 4242
    customer.save()
    sent = []
    from apps.notifications import tasks

    monkeypatch.setattr(tasks.send_telegram, "delay", lambda chat_id, text: sent.append((chat_id, text)))
    response = client.post(reverse("customers:send_code"), {"phone": customer.phone, "consent": "on"})
    assert response.status_code == 302
    assert sent and sent[0][0] == 4242


def test_code_rate_limit_per_minute(client, settings):
    settings.DEBUG = True
    assert client.post(reverse("customers:send_code"), {"phone": "+998935554433", "consent": "on"}).status_code == 302
    response = client.post(reverse("customers:send_code"), {"phone": "+998935554433", "consent": "on"})
    assert response.status_code == 429
    assert PhoneLoginCode.objects.count() == 1


def test_code_requires_consent_and_valid_phone(client, settings):
    settings.DEBUG = True
    assert client.post(reverse("customers:send_code"), {"phone": "+998935554433"}).status_code == 400
    assert client.post(reverse("customers:send_code"), {"phone": "123", "consent": "on"}).status_code == 400


def test_logout(client, customer):
    login_as(client, customer)
    response = client.post(reverse("customers:logout"))
    assert response.status_code == 302
    assert SESSION_KEY not in client.session
    assert client.get(reverse("customers:logout")).status_code == 405


# --- Kabinet ---------------------------------------------------------------------------


def test_cabinet_requires_login(client):
    response = client.get(reverse("customers:cabinet"))
    assert response.status_code == 302
    assert response["Location"].startswith(reverse("customers:login"))


def test_cabinet_lists_and_profile(client, customer, inquiry, region):
    login_as(client, customer)
    response = client.get(reverse("customers:cabinet"))
    assert response.status_code == 200
    assert inquiry.number in response.content.decode()
    response = client.post(
        reverse("customers:cabinet"),
        {"name": "Alisher aka", "region": region.pk, "city": "Chilonzor", "address": "", "customer_type": "workshop",
         "workshop_name": "Usta", "language": "ru"},
    )
    assert response.status_code == 302
    customer.refresh_from_db()
    assert customer.name == "Alisher aka" and customer.is_workshop and customer.language == "ru"


def test_login_page_redirects_logged_in(client, customer):
    login_as(client, customer)
    assert client.get(reverse("customers:login")).status_code == 302


# --- Garaj ----------------------------------------------------------------------------


def test_garage_anonymous_page(client):
    response = client.get(reverse("customers:garage"))
    assert response.status_code == 200
    assert "data-local-garage-form" in response.content.decode()
    # POST ro'yxatdan o'tmagan mijozda serverga yozmaydi
    client.post(reverse("customers:garage"), {"action": "add"})
    assert not GarageVehicle.objects.exists()


def test_garage_add_select_delete(client, customer, make_model):
    make, model = make_model
    login_as(client, customer)
    url = reverse("customers:garage")
    response = client.post(url, {"action": "add", "make": make.pk, "model": model.pk, "year": 2015, "vin": "jtm 12345"})
    assert response.status_code == 302
    first = GarageVehicle.objects.get()
    assert first.is_primary and first.vin == "JTM12345"
    client.post(url, {"action": "add", "make": make.pk, "title": "Ikkinchi"})
    second = GarageVehicle.objects.get(title="Ikkinchi")
    first.refresh_from_db()
    assert second.is_primary and not first.is_primary
    client.post(url, {"action": "select", "vehicle": first.pk})
    first.refresh_from_db()
    second.refresh_from_db()
    assert first.is_primary and not second.is_primary
    client.post(url, {"action": "delete", "vehicle": first.pk})
    second.refresh_from_db()
    assert second.is_primary
    assert GarageVehicle.objects.count() == 1
    # Header chip
    assert "Ikkinchi" in client.get(url).content.decode()


def test_garage_cannot_touch_foreign_vehicle(client, customer, make_model):
    make, _model = make_model
    other = Customer.objects.create(phone="+998977777777")
    vehicle = GarageVehicle.objects.create(customer=other, make=make)
    login_as(client, customer)
    response = client.post(reverse("customers:garage"), {"action": "delete", "vehicle": vehicle.pk})
    assert response.status_code == 404
    assert GarageVehicle.objects.filter(pk=vehicle.pk).exists()


def test_garage_add_invalid(client, customer, make_model):
    login_as(client, customer)
    response = client.post(reverse("customers:garage"), {"action": "add", "make": ""})
    assert response.status_code == 400
    assert not GarageVehicle.objects.exists()


def test_garage_sync(client, customer, make_model):
    make, model = make_model
    url = reverse("customers:garage_sync")
    payload = {
        "vehicles": [
            {"id": 1, "make": make.pk, "model": model.pk, "year": 2015, "vin": "", "title": "x"},
            {"id": 2, "make": make.pk, "model": None, "year": None, "vin": "ABCDE12345"},
            {"id": 3, "make": 999999},
            "junk",
        ],
        "active": 2,
    }
    assert client.post(url, json.dumps(payload), content_type="application/json").status_code == 403
    login_as(client, customer)
    response = client.post(url, json.dumps(payload), content_type="application/json")
    assert response.status_code == 200
    assert response.json() == {"ok": True, "added": 2, "count": 2}
    assert GarageVehicle.objects.get(is_primary=True).vin == "ABCDE12345"
    # Takroriy sinxronlash dublikat yaratmaydi
    response = client.post(url, json.dumps(payload), content_type="application/json")
    assert response.json()["count"] == 2
    assert client.post(url, "not json", content_type="application/json").status_code == 400


def test_models_options(client, make_model):
    make, model = make_model
    response = client.get(reverse("customers:models_options"), {"make": make.pk})
    assert response.status_code == 200
    assert f'value="{model.pk}"' in response.content.decode()
    response = client.get(reverse("customers:models_options"), {"make": ""})
    assert f'value="{model.pk}"' not in response.content.decode()


def test_makes_options(client, make_model):
    from apps.vehicles.models import VehicleType

    make, _model = make_model
    car = VehicleType.objects.get(code="car")
    html = client.get(reverse("customers:makes_options"), {"vehicle_type": car.pk}).content.decode()
    assert make.name in html
    other = VehicleType.objects.exclude(pk=car.pk).first()
    if other:
        html = client.get(reverse("customers:makes_options"), {"vehicle_type": other.pk}).content.decode()
        assert make.name not in html
