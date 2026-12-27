"""Bitta panel: Django admin bo'limlari menejer paneli ichida (/manager/boshqaruv/), bitta kirish va bitta menyu bilan."""

import re

import pytest
from django.contrib.staticfiles import finders
from django.urls import reverse
from django.utils import translation

from apps.accounts.models import User
from apps.core.models import BusinessSettings, Region
from apps.manager.menu import ADMIN_SECTIONS, admin_url
from apps.orders.services import confirm_order, create_order_from_quotes

pytestmark = pytest.mark.django_db
PASSWORD = "Sinov-parol-77"


@pytest.fixture(autouse=True)
def _restore_language():
    yield
    translation.activate("uz")


@pytest.fixture
def owner_client(client):
    owner = User.objects.create_user("ega", password=PASSWORD, role="owner", first_name="Ega")
    client.force_login(owner)
    return client


@pytest.fixture
def order(quoted_inquiry, region):
    items = list(quoted_inquiry.items.all())
    quotes = [items[0].quotes.get(kind="original"), items[1].quotes.get()]
    return confirm_order(create_order_from_quotes(quoted_inquiry, quotes, region=region, city="Yunusobod"))


def test_admin_pages_use_panel_shell(owner_client):
    html = owner_client.get(reverse("admin:catalog_part_changelist")).content.decode()
    # Dizayn uslublari Django'nikidan KEYIN yuklanadi, aks holda ranglar ustun kelmaydi
    order = [html.index(name) for name in ("admin/css/base", "admin/css/responsive", "css/tokens", "css/admin")]
    assert order == sorted(order)
    assert "manager-nav" in html and 'class="topbar"' in html
    for name in ("manager:dashboard", "manager:order_list", "manager:more"):
        assert f'href="{reverse(name)}"' in html
    assert "data-theme-toggle" in html and "admin/js/theme" not in html
    assert "user-tools" not in html and "breadcrumbs" not in html


@pytest.mark.parametrize("old, new", [
    ("/admin/", "/manager/boshqaruv/"),
    ("/admin/catalog/part/?q=a%20b", "/manager/boshqaruv/catalog/part/?q=a%20b"),
    ("/ru/admin/core/region/", "/ru/manager/boshqaruv/core/region/"),
    ("/admin//evil.example/", "/manager/boshqaruv//evil.example/"),
])
def test_old_admin_urls_redirect(client, old, new):
    response = client.get(old)
    assert response.status_code == 302 and response["Location"] == new


def test_single_login(client):
    User.objects.create_user("ega", password=PASSWORD, role="owner")
    url = reverse("admin:catalog_part_changelist")
    response = client.get("/admin/catalog/part/", follow=True)
    assert response.request["PATH_INFO"] == reverse("manager:login")
    assert "manager/login.html" in [t.name for t in response.templates]
    response = client.post(reverse("manager:login"), {"username": "ega", "password": PASSWORD, "next": url})
    assert response["Location"] == url
    # Kirgan foydalanuvchi eski kirish manzilida: tashqi saytga yo'naltirilmaydi
    response = client.get(reverse("admin:login"), {"next": "https://evil.example/"})
    assert response["Location"] == reverse("manager:dashboard")
    response = client.post(reverse("admin:logout"))
    assert response["Location"] == reverse("manager:login") and "_auth_user_id" not in client.session


def test_menu_lists_every_section(owner_client):
    html = owner_client.get(reverse("manager:more")).content.decode()
    for _title, rows in ADMIN_SECTIONS:
        for label, _icon in rows:
            url = admin_url(label)
            assert f'href="{url}"' in html
            assert owner_client.get(url).status_code == 200, url
    assert "/admin/" not in html


def test_manager_has_no_admin_sections(client, manager_user):
    client.force_login(manager_user)
    response = client.get(reverse("manager:more"))
    assert response.status_code == 200
    html = response.content.decode()
    assert "/boshqaruv/" not in html


@pytest.mark.parametrize("model, page", [
    ("accounts_user", "staff"), ("core_businesssettings", "settings"), ("core_holiday", "holidays"),
    ("suppliers_currencyrate", "rates"), ("orders_order", "order_list"), ("orders_paymentqr", "payment_qrs"),
    ("orders_paymentclaim", "payment_claims"), ("inquiries_inquiry", "inquiry_list"),
])
def test_duplicate_lists_open_in_panel(owner_client, model, page):
    url = reverse(f"admin:{model}_changelist")
    assert owner_client.get(url).url == reverse(f"manager:{page}")
    assert owner_client.get(url, {"_popup": "1"}).status_code == 200  # tanlash oynasi ishlayveradi


def test_order_edit_returns_to_panel_order(owner_client, order):
    url = reverse("admin:orders_order_change", args=[order.pk])
    page = reverse("manager:order", kwargs={"pk": order.pk})
    assert f'href="{url}"' in owner_client.get(page).content.decode()
    response = owner_client.get(url)
    assert f'class="back" href="{page}"' in response.content.decode()
    data = {}
    forms = [response.context["adminform"].form]
    for formset in response.context["inline_admin_formsets"]:
        forms += [formset.formset.management_form, *formset.formset.forms]
    for form in forms:
        for field in form:
            value = field.value()
            if value is None or value is False:
                continue
            widget = field.field.widget
            if hasattr(widget, "decompress") and not isinstance(value, (list, tuple)):
                for i, part in enumerate(widget.decompress(value)):
                    data[f"{field.html_name}_{i}"] = "" if part is None else str(part)
            else:
                data[field.html_name] = field.field.prepare_value(value)
    data["address"] = "Yangi manzil 7"
    response = owner_client.post(url, data)
    assert response.status_code == 302, response.context["errors"]
    assert response["Location"] == page
    order.refresh_from_db()
    assert order.address == "Yangi manzil 7"


def test_all_settings_are_on_one_page(owner_client):
    """Sozlamalarning hammasi panelda: boshqa joydan qidirish shart emas."""
    form = owner_client.get(reverse("manager:settings")).context["form"]
    names = set(form.fields)
    translated = {"working_hours", "payment_instructions"}
    model_fields = {
        f.name for f in BusinessSettings._meta.fields if f.editable and not f.primary_key and f.name not in translated
    }
    assert model_fields <= names, model_fields - names


def test_changelist_heading_is_section_name(owner_client):
    html = owner_client.get(reverse("admin:catalog_part_changelist")).content.decode()
    assert '<h1 class="topbar-title">Qismlar</h1>' in html
    assert "Qo‘shish: qism" in html
    for english in ("Select ", "Show counts", "Start typing", ">Go<", "Django administration"):
        assert english not in html, english


def test_order_model_is_not_translated_as_sort_order(owner_client, order):
    html = owner_client.get(reverse("admin:orders_order_change", args=[order.pk])).content.decode()
    assert '<h1 class="topbar-title">Tahrirlash: buyurtma</h1>' in html


@pytest.mark.parametrize("lang, prefix, heading", [
    ("uz", "", "Viloyatlar"), ("uz-cyrl", "/uz-cyrl", "Вилоятлар"), ("ru", "/ru", "Области"), ("en", "/en", "Regions"),
])
def test_admin_pages_open_in_all_languages(owner_client, lang, prefix, heading):
    region = Region.objects.create(name="Sinov viloyati")
    with translation.override(lang):
        urls = [reverse(name) for name in (
            "admin:core_region_changelist", "admin:accounts_user_add", "admin:password_change",
            "admin:catalog_part_add", "admin:core_counter_changelist",
        )] + [reverse(f"admin:core_region_{page}", args=[region.pk]) for page in ("change", "delete", "history")]
    for i, url in enumerate(urls):
        assert url.startswith(f"{prefix}/manager/boshqaruv/")
        response = owner_client.get(url)
        assert response.status_code == 200, url
        assert response.headers["X-Frame-Options"] == "DENY"
        if i == 0:
            assert f'<h1 class="topbar-title">{heading}</h1>' in response.content.decode()


def test_admin_css_uses_only_known_tokens():
    known = set()
    for name in ("css/tokens.css", "css/admin.css"):
        with open(finders.find(name), encoding="utf-8") as fh:
            css = fh.read()
        known |= set(re.findall(r"(--[\w-]+)\s*:", css))
    assert not {name for name in re.findall(r"var\((--[\w-]+)", css) if name not in known}
