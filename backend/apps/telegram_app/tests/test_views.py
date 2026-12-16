"""Mini App: /tg/ kirish oqimi, kontakt orqali bog'lash, sarlavhalar (CSP, X-Frame-Options) va cookie'lar."""

import sys
import time
from pathlib import Path

import pytest
from django.urls import reverse
from django.utils import timezone, translation

from apps.customers.middleware import SESSION_KEY
from apps.customers.models import Customer
from apps.telegram_app import utils

from .test_initdata import TOKEN, USER, make_init_data

REPO_DIR = str(Path(__file__).resolve().parents[4])
if REPO_DIR not in sys.path:
    sys.path.insert(0, REPO_DIR)

pytestmark = pytest.mark.django_db

TG_ID = USER["id"]


@pytest.fixture(autouse=True)
def _mini_app_settings(settings):
    settings.TELEGRAM_BOT_TOKEN = TOKEN
    settings.TELEGRAM_BOT_USERNAME = "zap_test_bot"
    settings.TELEGRAM_INITDATA_MAX_AGE = 86400
    translation.activate("uz")
    yield
    translation.activate("uz")


@pytest.fixture
def verified_customer(customer):
    customer.telegram_id = TG_ID
    customer.telegram_verified_at = timezone.now()
    customer.save()
    return customer


def auth(client, init_data=None, **extra):
    data = {"init_data": make_init_data() if init_data is None else init_data, **extra}
    return client.post(reverse("tgapp:auth"), data)


# --- Kirish nuqtasi -------------------------------------------------------------------------------


def test_entry_page_loads_telegram_script(client):
    response = client.get(reverse("tgapp:entry"))
    assert response.status_code == 200
    html = response.content.decode()
    assert "https://telegram.org/js/telegram-web-app.js" in html
    assert "js/tgapp.js" in html
    assert 'data-tg-entry' in html and reverse("tgapp:auth") in html
    assert "privacy" in html  # rozilik matni (maxfiylik siyosati havolasi)
    assert "csrftoken" in response.cookies


def test_telegram_script_not_loaded_on_normal_pages(client):
    html = client.get(reverse("pages:home")).content.decode()
    assert "telegram.org/js/telegram-web-app.js" not in html
    assert "data-tg " not in html and "data-tg>" not in html


# --- initData tekshiruvi va kirish ----------------------------------------------------------------


def test_verified_customer_is_logged_in(client, verified_customer):
    client.get(reverse("tgapp:entry"))
    old_key = client.session.session_key
    response = auth(client, next="/katalog/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    # Telegram tili (ru) emas, mijoz yozuvidagi til (uz) — standart tilda yo'l prefikssiz
    assert data["redirect"] == "/katalog/"
    assert client.session[SESSION_KEY] == verified_customer.pk
    assert client.session[utils.SESSION_WEBAPP] is True
    assert client.session.session_key != old_key  # sessiya kaliti yangilandi
    verified_customer.refresh_from_db()
    assert verified_customer.last_login_at is not None
    # Endi sahifalarda Mini App skripti va belgisi bor
    html = client.get(reverse("pages:home")).content.decode()
    assert "telegram.org/js/telegram-web-app.js" in html and " data-tg " in html


@pytest.mark.parametrize(
    "init_data",
    [
        make_init_data().replace("5550001", "5550002"),  # o'zgartirilgan
        make_init_data(token="999:OTHER"),  # boshqa bot
        make_init_data(drop_hash=True),
        make_init_data(auth_date=int(time.time()) - 2 * 86400),  # eskirgan
        make_init_data(auth_date=int(time.time()) + 3600),  # kelajakdagi sana
    ],
)
def test_invalid_init_data_rejected(client, verified_customer, init_data):
    response = auth(client, init_data=init_data)
    assert response.status_code == 403
    assert response.json()["status"] == "error"
    assert SESSION_KEY not in client.session
    assert utils.SESSION_WEBAPP not in client.session


def test_missing_bot_token_rejected(client, verified_customer, settings):
    settings.TELEGRAM_BOT_TOKEN = ""
    response = auth(client)
    assert response.status_code == 403
    assert SESSION_KEY not in client.session


def test_auth_requires_csrf(verified_customer):
    from django.test import Client

    client = Client(enforce_csrf_checks=True)
    assert auth(client).status_code == 403
    client.get(reverse("tgapp:entry"))
    token = client.cookies["csrftoken"].value
    response = client.post(reverse("tgapp:auth"), {"init_data": make_init_data()}, HTTP_X_CSRFTOKEN=token)
    assert response.status_code == 200 and response.json()["status"] == "ok"


def test_unverified_customer_is_not_logged_in(client, customer):
    # Telegram ID qo'lda yozilgan (tasdiqlanmagan) — kirish yo'q, kontakt so'raladi
    Customer.objects.filter(pk=customer.pk).update(telegram_id=TG_ID, telegram_verified_at=None)
    data = auth(client, login="1").json()
    assert data["status"] == "pending"
    assert SESSION_KEY not in client.session
    assert client.session[utils.SESSION_PENDING] == TG_ID


def test_unknown_user_can_browse_without_login(client):
    data = auth(client).json()
    # Kirish so'ralmagan: sayt kirmasdan ochiladi, boshlang'ich til Telegram tilidan (ru)
    assert data["status"] == "pending"
    assert data["redirect"] == "/ru/"
    assert SESSION_KEY not in client.session
    # Boshlang'ich til faqat bir marta: keyingi safar sahifa tili hurmat qilinadi
    assert auth(client).json()["redirect"] == "/"


def test_bot_language_preferred_over_telegram_language(client):
    from django.core.cache import cache

    cache.set(utils.BOT_LANG_CACHE_KEY.format(TG_ID), "en")
    assert auth(client).json()["redirect"] == "/en/"


def test_other_customer_session_is_logged_out(client, customer, verified_customer):
    other = Customer.objects.create(phone="+998909999999", name="Boshqa")
    session = client.session
    session[SESSION_KEY] = other.pk
    session.save()
    auth(client)
    assert client.session[SESSION_KEY] == verified_customer.pk


def test_unsafe_next_is_ignored(client, verified_customer):
    assert auth(client, next="https://evil.example/").json()["redirect"] == "/"
    assert auth(client, next="//evil.example/").json()["redirect"] == "/"
    assert auth(client, next="/manager/").json()["redirect"] == "/"


# --- Kontakt orqali kirish: Mini App → bot → /tg/status/ ---------------------------------------------


def test_pending_flow_bot_contact_binds_and_status_logs_in(client, customer):
    from bot import services as bot_services

    # Kirish talab qilinadigan sahifa → Mini App kirish qadami (oddiy kirish sahifasi emas)
    session = client.session
    session[utils.SESSION_WEBAPP] = True
    session.save()
    response = client.get(reverse("customers:cabinet"))
    login_url = response["Location"]
    assert response.status_code == 302 and "/kirish/" in login_url
    response = client.get(login_url)
    assert response.status_code == 302
    assert response["Location"].startswith(reverse("tgapp:entry") + "?login=1")
    assert "next=%2Fkabinet%2F" in response["Location"]

    # initData: mijoz hali bog'lanmagan → kirish qadami (sahifa tili saqlanadi — boshlang'ich til allaqachon tanlangan)
    session = client.session
    session[utils.SESSION_LANG_DONE] = True
    session.save()
    data = auth(client, login="1", next="/kabinet/").json()
    assert data == {"status": "pending", "redirect": "", "message": ""}
    assert client.get(reverse("tgapp:status")).json()["status"] == "pending"

    # Rozilik (maxfiylik siyosati) → requestContact
    assert client.post(reverse("tgapp:consent"), {}).status_code == 400
    assert client.post(reverse("tgapp:consent"), {"consent": "1"}).json()["status"] == "ok"

    # Begona kontakt bog'lanmaydi
    assert bot_services.save_verified_contact(TG_ID, 42, customer.phone) is None
    assert client.get(reverse("tgapp:status")).json()["status"] == "pending"

    # Telegram kontaktni botga yuboradi (contact.user_id == yuboruvchi) → bot mijozni bog'laydi
    bot_services.save_verified_contact(TG_ID, TG_ID, customer.phone, "Alisher")
    data = client.get(reverse("tgapp:status")).json()
    assert data == {"status": "ok", "redirect": "/kabinet/", "message": ""}
    assert client.session[SESSION_KEY] == customer.pk
    assert utils.SESSION_PENDING not in client.session
    customer.refresh_from_db()
    assert customer.telegram_id == TG_ID and customer.telegram_verified_at is not None
    assert customer.consent_at is not None
    assert client.get(reverse("customers:cabinet")).status_code == 200
    # Takroriy so'rov — allaqachon kirgan
    assert client.get(reverse("tgapp:status")).json()["status"] == "ok"


def test_login_step_redirects_to_user_language(client):
    data = auth(client, login="1", next="/kabinet/").json()
    # Telegram tili ru: kirish qadami /ru/tg/ da ko'rsatiladi
    assert data["status"] == "pending"
    assert data["redirect"].startswith("/ru/tg/?")
    assert "login=1" in data["redirect"]
    with translation.override("ru"):
        auth_url = reverse("tgapp:auth")
    response = client.post(auth_url, {"init_data": make_init_data(), "login": "1", "next": "/kabinet/"})
    assert response.json()["redirect"] == ""
    assert client.session[utils.SESSION_NEXT] == "/ru/kabinet/"


def test_status_and_consent_without_pending(client):
    assert client.get(reverse("tgapp:status")).json()["status"] == "expired"
    assert client.post(reverse("tgapp:consent"), {"consent": "1"}).status_code == 409


def test_normal_login_page_outside_mini_app(client):
    assert client.get(reverse("customers:login")).status_code == 200


# --- Sarlavhalar: iframe (Telegram Web) va clickjacking ------------------------------------------


def test_customer_pages_frameable_only_by_telegram(client):
    for url in (reverse("tgapp:entry"), reverse("pages:home"), reverse("customers:login")):
        response = client.get(url)
        assert "X-Frame-Options" not in response, url
        csp = response["Content-Security-Policy"]
        assert "frame-ancestors 'self' https://web.telegram.org https://*.telegram.org" in csp


def test_staff_pages_never_framed(client):
    for url in ("/manager/", "/manager/login/", "/ru/manager/", "/admin/", "/admin/login/"):
        response = client.get(url)
        assert response["X-Frame-Options"] == "DENY", url
        assert "frame-ancestors 'none'" in response["Content-Security-Policy"], url


@pytest.fixture
def secure_cookies(settings):
    settings.SESSION_COOKIE_SECURE = True
    settings.CSRF_COOKIE_SECURE = True


def test_mini_app_cookies_are_cross_site(client, verified_customer, secure_cookies):
    response = client.get(reverse("tgapp:entry"))
    csrf = response.cookies["csrftoken"]
    assert csrf["samesite"] == "None" and csrf["secure"]
    response = auth(client)
    session_cookie = response.cookies["sessionid"]
    assert session_cookie["samesite"] == "None" and session_cookie["secure"]
    # Keyingi sahifalarda ham (sessiyada Mini App belgisi): chiqishda sessiya kaliti yangilanadi
    response = client.post(reverse("customers:logout"))
    assert response.cookies["sessionid"]["samesite"] == "None"


def test_normal_site_cookies_stay_lax(client, secure_cookies):
    response = client.get(reverse("customers:login"))
    assert response.cookies["csrftoken"]["samesite"] == "Lax"
    assert response.cookies["sessionid"]["samesite"] == "Lax"


def test_iframe_request_gets_cross_site_cookies(client, secure_cookies):
    response = client.get(reverse("customers:login"), HTTP_SEC_FETCH_DEST="iframe")
    assert response.cookies["csrftoken"]["samesite"] == "None"
