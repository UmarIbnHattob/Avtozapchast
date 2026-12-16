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
    import sys
    from pathlib import Path

    repo = str(Path(__file__).resolve().parents[4])
    if repo not in sys.path:
        sys.path.insert(0, repo)
    from bot import services as bot_services

    settings.TELEGRAM_BOT_USERNAME = "zap_test_bot"
    response = client.get(reverse("customers:login") + "?next=/kabinet/")
    token = response.context["tg_token"]
    assert f"https://t.me/zap_test_bot?start=login_{token.token}" in response.content.decode()
    poll_url = reverse("customers:telegram_poll", kwargs={"token": token.token})
    verify_url = reverse("customers:telegram_verify", kwargs={"token": token.token})

    # Bot hali tasdiqlamagan
    response = client.get(poll_url, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert "HX-Redirect" not in response
    # Bot kontaktni tasdiqladi va kod berdi
    outcome = bot_services.confirm_login(token.token, 4242, 4242, customer.phone)
    assert outcome.result == bot_services.LoginResult.OK
    response = client.get(poll_url, HTTP_HX_REQUEST="true")
    # Darhol kiritilmaydi — sahifa kod shakli bilan qayta ochiladi
    assert response["HX-Redirect"] == reverse("customers:login")
    assert SESSION_KEY not in client.session
    response = client.get(reverse("customers:login"))
    assert response.context["tg_confirmed"] and verify_url in response.content.decode()
    # Noto'g'ri kod
    wrong = "000000" if outcome.code != "000000" else "111111"
    assert client.post(verify_url, {"tg-code": wrong}).status_code == 400
    assert SESSION_KEY not in client.session
    response = client.post(verify_url, {"tg-code": outcome.code})
    assert response.status_code == 302 and response["Location"] == "/kabinet/"
    assert client.session[SESSION_KEY] == customer.pk
    token.refresh_from_db()
    assert token.used_at is not None
    # Qayta ishlatib bo'lmaydi
    assert client.get(poll_url, HTTP_HX_REQUEST="true").status_code == 404


def test_telegram_login_phishing_other_browser(client, customer, settings):
    """Hujumchi brauzeridagi token: jabrlanuvchi botda tasdiqlasa ham, kodsiz hujumchi kira olmaydi."""
    settings.TELEGRAM_BOT_USERNAME = "zap_test_bot"
    token = client.get(reverse("customers:login")).context["tg_token"]
    token.customer, token.confirmed_at = customer, timezone.now()
    real_code = token.set_code()  # jabrlanuvchining Telegramida qoladi
    token.save()
    poll_url = reverse("customers:telegram_poll", kwargs={"token": token.token})
    client.get(poll_url, HTTP_HX_REQUEST="true")
    assert SESSION_KEY not in client.session
    verify_url = reverse("customers:telegram_verify", kwargs={"token": token.token})
    for code in [c for c in ("000001", "000002", "000003", "000004", "000005", "000006") if c != real_code][:5]:
        client.post(verify_url, {"tg-code": code})
    # Urinishlar tugadi: to'g'ri kod ham endi ishlamaydi
    client.post(verify_url, {"tg-code": real_code})
    token.refresh_from_db()
    assert token.used_at is not None and SESSION_KEY not in client.session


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
    customer.telegram_verified_at = timezone.now()
    customer.save()
    sent = []
    from apps.notifications import tasks

    monkeypatch.setattr(tasks.send_telegram, "delay", lambda chat_id, text: sent.append((chat_id, text)))
    response = client.post(reverse("customers:send_code"), {"phone": customer.phone, "consent": "on"})
    assert response.status_code == 302
    assert sent and sent[0][0] == 4242


def test_code_not_sent_to_unverified_telegram(client, customer, settings, monkeypatch):
    """Tasdiqlanmagan (masalan, admin qo'lda yozgan yoki eski) bog'lanishga kirish kodi yuborilmaydi."""
    settings.DEBUG = True
    settings.TELEGRAM_BOT_TOKEN = "x"
    customer.telegram_id = 4242
    customer.save()
    sent = []
    from apps.notifications import tasks

    monkeypatch.setattr(tasks.send_telegram, "delay", lambda chat_id, text: sent.append((chat_id, text)))
    response = client.post(reverse("customers:send_code"), {"phone": customer.phone, "consent": "on"})
    assert response.status_code == 302 and sent == []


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
    assert response.json() == {"ok": True, "added": 2, "count": 2, "stored": ["1", "2"]}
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


# --- Tekshiruv (QA) tuzatishlari ---------------------------------------------------------


def test_resend_code_too_soon_shows_error_in_code_step(client, settings):
    """#10: "Kodni qayta yuborish" daqiqa ichida bosilsa — xabar kod qadamida ko'rinadi."""
    settings.DEBUG = True
    client.post(reverse("customers:send_code"), {"phone": "+998935554433", "consent": "on"})
    response = client.post(reverse("customers:send_code"), {"phone": "+998935554433", "consent": "on"})
    assert response.status_code == 429
    html = response.content.decode()
    assert response.context["code_phone"]
    assert 'class="errorlist nonfield"' in html
    assert str(response.context["phone_form"].non_field_errors()[0]) in html


def test_garage_sync_keeps_vin_only_vehicle(client, customer):
    """#7: brauzer garajidagi faqat VIN li avtomobil kirgandan keyin yo'qolmaydi."""
    login_as(client, customer)
    payload = {"vehicles": [{"id": 7, "make": None, "model": None, "year": None, "vin": "jtmhv05j604123456"}], "active": 7}
    response = client.post(reverse("customers:garage_sync"), json.dumps(payload), content_type="application/json")
    assert response.status_code == 200
    assert response.json()["stored"] == ["7"]
    vehicle = GarageVehicle.objects.get(customer=customer)
    assert vehicle.vin == "JTMHV05J604123456" and vehicle.make is None and vehicle.is_primary
    # Takroriy sinxronlash dublikat yaratmaydi
    client.post(reverse("customers:garage_sync"), json.dumps(payload), content_type="application/json")
    assert GarageVehicle.objects.filter(customer=customer).count() == 1


def test_garage_sync_rejects_empty_vehicle_and_reports_stored(client, customer, make_model):
    make, _model = make_model
    login_as(client, customer)
    payload = {"vehicles": [{"id": 1, "make": None, "vin": ""}, {"id": 2, "make": make.pk}]}
    response = client.post(reverse("customers:garage_sync"), json.dumps(payload), content_type="application/json")
    assert response.json()["stored"] == ["2"]


@pytest.mark.parametrize(
    "vehicle",
    [
        {"id": 1, "make": "MAKE", "title": 12345, "custom": True},
        {"id": 1, "make": "MAKE", "title": {"x": 1}, "custom": True},
        {"id": 1, "make": {"x": 1}, "model": [1], "year": {"y": 2}, "vin": ["A"]},
        {"id": {"a": 1}, "make": "MAKE", "year": "abc"},
    ],
)
def test_garage_sync_malformed_values_no_500(client, customer, make_model, vehicle):
    """#13: noto'g'ri turdagi JSON qiymatlar 500 bermaydi."""
    make, _model = make_model
    vehicle = {k: (make.pk if v == "MAKE" else v) for k, v in vehicle.items()}
    login_as(client, customer)
    response = client.post(
        reverse("customers:garage_sync"), json.dumps({"vehicles": [vehicle]}), content_type="application/json"
    )
    assert response.status_code == 200
    assert response.json()["ok"]


@pytest.mark.parametrize("value", ["abc", "", "1.5", "-1"])
def test_garage_select_malformed_vehicle_404(client, customer, value):
    login_as(client, customer)
    response = client.post(reverse("customers:garage"), {"action": "select", "vehicle": value})
    assert response.status_code == 404
    response = client.post(reverse("customers:garage"), {"action": "delete", "vehicle": value})
    assert response.status_code == 404


def test_garage_form_lists_models_without_js(client, customer, make_model):
    make, model = make_model
    login_as(client, customer)
    html = client.get(reverse("customers:garage")).content.decode()
    assert f'<optgroup label="{make.name}">' in html
    # Marka tanlanmay model tanlansa — marka modeldan olinadi
    response = client.post(reverse("customers:garage"), {"action": "add", "model": model.pk})
    assert response.status_code == 400  # qo'lda qo'shishda marka majburiy
    response = client.post(reverse("customers:garage"), {"action": "add", "make": make.pk, "model": model.pk})
    assert response.status_code == 302
