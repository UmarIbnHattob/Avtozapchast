"""QA 2-tur: Mini App cookie middleware xodimlar sahifalari va xodim sessiyasida SameSite'ni bo'shatmaydi."""

import pytest
from django.urls import reverse

from apps.telegram_app import utils

pytestmark = pytest.mark.django_db


@pytest.fixture
def secure_cookies(settings):
    settings.SESSION_COOKIE_SECURE = True
    settings.CSRF_COOKIE_SECURE = True


def _flag_mini_app(client):
    session = client.session
    session[utils.SESSION_WEBAPP] = True
    session.save()


@pytest.mark.parametrize("url", ["/manager/kirish/", "/ru/manager/kirish/", "/en/manager/kirish/", "/admin/login/"])
def test_staff_login_pages_keep_lax_cookies_in_iframe(client, secure_cookies, url):
    response = client.get(url, HTTP_SEC_FETCH_DEST="iframe")
    assert response.cookies["csrftoken"]["samesite"] == "Lax", url


def test_staff_login_with_mini_app_flag_keeps_lax_session(client, secure_cookies, manager_user):
    _flag_mini_app(client)
    client.get(reverse("manager:login"))
    response = client.post(reverse("manager:login"), {"username": "menejer", "password": "Parol-12345"})
    assert response.status_code == 302
    assert response.cookies["sessionid"]["samesite"] == "Lax"


def test_admin_login_with_mini_app_flag_keeps_lax_session(client, secure_cookies, admin_user_obj):
    _flag_mini_app(client)
    response = client.post("/admin/login/", {"username": "admin", "password": "Parol-12345", "next": "/admin/"})
    assert response.status_code == 302
    assert response.cookies["sessionid"]["samesite"] == "Lax"


def test_staff_session_in_mini_app_keeps_lax(client, secure_cookies, manager_user):
    """Xodim sessiyasi Mini App sahifasida (/tg/, iframe, sessiyada belgi) ham Lax qoladi."""
    client.force_login(manager_user)
    _flag_mini_app(client)
    response = client.get(reverse("tgapp:entry"), HTTP_SEC_FETCH_DEST="iframe")
    assert response.cookies["csrftoken"]["samesite"] == "Lax"


def test_customer_iframe_still_gets_cross_site_cookies(client, secure_cookies):
    response = client.get(reverse("customers:login"), HTTP_SEC_FETCH_DEST="iframe")
    assert response.cookies["csrftoken"]["samesite"] == "None"
