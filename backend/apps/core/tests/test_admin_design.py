"""To'liq admin panel (/admin/) saytning dizaynida va tanlangan tilda ochiladi."""

import re

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse
from django.utils import translation

from apps.accounts.models import User

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _restore_language():
    yield
    translation.activate("uz")


@pytest.fixture
def owner_client(client):
    owner = User.objects.create_user("ega", password="Sinov-parol-77", role="owner", first_name="Ega")
    client.force_login(owner)
    return client


def test_admin_uses_site_design(owner_client):
    html = owner_client.get(reverse("admin:index")).content.decode()
    # Django uslublaridan KEYIN yuklanadi, aks holda ranglar ustun kelmaydi
    order = [html.index(name) for name in ("admin/css/base", "admin/css/responsive", "css/tokens", "css/admin")]
    assert order == sorted(order)
    assert reverse("manager:dashboard") in html
    assert "zap.theme" in html
    assert "admin/js/theme" not in html  # mavzu sayt bilan umumiy, Django'niki ishlatilmaydi


def test_admin_login_page_is_branded(client):
    html = client.get(reverse("admin:login")).content.decode()
    assert "admin-word" in html
    assert "css/admin" in html


def test_changelist_heading_is_section_name(owner_client):
    html = owner_client.get(reverse("admin:accounts_user_changelist")).content.decode()
    assert "<h1>Xodimlar</h1>" in html
    assert "Qo‘shish: xodim" in html
    for english in ("Select ", "Show counts", "Start typing", "First name", ">Go<", "Django administration"):
        assert english not in html, english


@pytest.mark.parametrize("lang, prefix, heading", [
    ("uz", "", "Xodimlar"), ("uz-cyrl", "/uz-cyrl", "Ходимлар"), ("ru", "/ru", "Сотрудники"), ("en", "/en", "Staff"),
])
def test_admin_pages_open_in_all_languages(owner_client, lang, prefix, heading):
    with translation.override(lang):
        urls = [reverse(name) for name in (
            "admin:accounts_user_changelist", "admin:index", "admin:accounts_user_add", "admin:password_change",
            "admin:catalog_part_add", "admin:core_counter_changelist",
        )]
    for i, url in enumerate(urls):
        assert url.startswith(f"{prefix}/admin/")
        response = owner_client.get(url)
        assert response.status_code == 200, url
        assert response.headers["X-Frame-Options"] == "DENY"
        if i == 0:
            assert f"<h1>{heading}</h1>" in response.content.decode()


def test_admin_css_uses_only_known_tokens():
    known = set()
    for name in ("css/tokens.css", "css/admin.css"):
        with open(finders.find(name), encoding="utf-8") as fh:
            css = fh.read()
        known |= set(re.findall(r"(--[\w-]+)\s*:", css))
    assert not {name for name in re.findall(r"var\((--[\w-]+)", css) if name not in known}
