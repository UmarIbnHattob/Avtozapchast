"""Panel ichida qidiruv: "Yana" menyusi va Biznes sozlamalari (saralash — static/js/manager.js)."""

import re

import pytest
from django.urls import reverse

from apps.manager.staff_forms import SETTINGS_FIELDS

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(django_user_model):
    return django_user_model.objects.create_user(username="ega", password="Sinov-parol-77", role="owner")


def test_more_page_finds_every_setting(client, owner):
    client.force_login(owner)
    html = client.get(reverse("manager:more")).content.decode()
    assert "data-panel-search" in html
    url = reverse("manager:settings")
    for name in SETTINGS_FIELDS:
        assert f'href="{url}#field-{name}"' in html, name
    # Qatorda matn barcha tillarda: qaysi tilda yozilsa ham topiladi
    row = re.search(r'data-search="([^"]*)"><a class="list-row" href="%s"' % re.escape(reverse("manager:rates")), html)
    assert {"Valyuta kurslari", "Валюта курслари", "Курсы валют", "Currency rates"} <= {
        t for t in ("Valyuta kurslari", "Валюта курслари", "Курсы валют", "Currency rates") if t in row.group(1)
    }


def test_settings_page_fields_are_searchable(client, owner):
    client.force_login(owner)
    html = client.get(reverse("manager:settings")).content.decode()
    assert "data-panel-search" in html
    for name in SETTINGS_FIELDS:
        assert re.search(r'data-search-item data-search="[^"]+">\s*<div class="field[^"]*" id="field-%s"' % name, html), name
    # Qidiruv maydoni shakl ichida emas: sozlama bilan birga yuborilmaydi
    assert html.index("data-panel-search") < html.index('id="settings-form"')


def test_manager_search_finds_settings(client, manager_user):
    client.force_login(manager_user)
    html = client.get(reverse("manager:more")).content.decode()
    assert "data-panel-search" in html
    assert f'{reverse("manager:settings")}#field-' in html
