"""Menejer paneli: xabarni joylash → nomzodlar → shaklni to'ldirish (hech narsa avtomatik saqlanmaydi)."""

import datetime as dt
import html
import json
import re
from decimal import Decimal

import pytest
from django.contrib import admin
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.assistant import providers
from apps.assistant.models import AITask, AIUsage
from apps.inquiries.models import Quote

pytestmark = pytest.mark.django_db

FILL_RE = re.compile(r'data-fill="([^"]*)"')


@pytest.fixture
def staff_client(manager_user):
    client = Client()
    client.force_login(manager_user)
    return client


@pytest.fixture
def admin_client_panel(admin_user_obj):
    client = Client()
    client.force_login(admin_user_obj)
    return client


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("network call in test")

    monkeypatch.setattr(providers, "urlopen", fail)


def fills(response) -> list[dict]:
    return [json.loads(html.unescape(raw)) for raw in FILL_RE.findall(response.content.decode())]


def parse_url(item):
    return reverse("manager:assistant_parse", kwargs={"item_pk": item.pk})


def test_inquiry_page_has_assistant_box(staff_client, inquiry):
    item = inquiry.items.first()
    response = staff_client.get(reverse("manager:inquiry", kwargs={"pk": inquiry.pk}))
    content = response.content.decode()
    assert response.status_code == 200
    assert parse_url(item) in content
    assert f'data-assist="q{item.pk}"' in content
    assert reverse("manager:assistant_catalog", kwargs={"item_pk": item.pk}) in content


def test_quote_edit_page_has_assistant_box(staff_client, quoted_inquiry):
    quote = Quote.objects.filter(item__inquiry=quoted_inquiry).first()
    response = staff_client.get(reverse("manager:quote_edit", kwargs={"pk": quote.pk}))
    assert response.status_code == 200
    assert 'data-assist="q"' in response.content.decode()


def test_parse_returns_candidates_with_fill_values(staff_client, inquiry):
    item = inquiry.items.first()
    text = "1) 48510-60320 Toyota оригинал 85$ 7-10 дней\n2) KYB 339101 аналог 62,50 USD 5-7 days"
    response = staff_client.post(parse_url(item), {"text": text, "prefix": f"q{item.pk}"}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    p = f"q{item.pk}"
    assert fills(response) == [
        {f"{p}-part_number": "48510-60320", f"{p}-brand_name": "Toyota", f"{p}-cost": "85", f"{p}-currency": "USD",
         f"{p}-lead_time_min": "7", f"{p}-lead_time_max": "10", f"{p}-kind": "original"},
        {f"{p}-part_number": "339101", f"{p}-brand_name": "KYB", f"{p}-cost": "62.5", f"{p}-currency": "USD",
         f"{p}-lead_time_min": "5", f"{p}-lead_time_max": "7", f"{p}-kind": "analog"},
    ]
    assert Quote.objects.count() == 0  # hech narsa saqlanmaydi


def test_candidate_fill_values_are_valid_quote_form_data(staff_client, inquiry, usd_rate):
    """Nomzod qiymatlari variant shakli maydonlariga mos: to'ldirilgan shakl odatdagidek saqlanadi."""
    item = inquiry.items.first()
    p = f"q{item.pk}"
    response = staff_client.post(parse_url(item), {"text": "KYB 339101 — $62.50, аналог, 5-7 дней", "prefix": p})
    (values,) = fills(response)
    data = {
        f"{p}-kind": "original", f"{p}-brand_name": "", f"{p}-part_number": "", f"{p}-supplier": "",
        f"{p}-cost": "", f"{p}-currency": "USD", f"{p}-markup_percent": "20", f"{p}-sale_price": "",
        f"{p}-shipping_method": "air", f"{p}-shipping_note": "", f"{p}-weight_kg": "", f"{p}-shipping_cost": "",
        f"{p}-shipping_price": "", f"{p}-lead_time_min": "5", f"{p}-lead_time_max": "21",
        f"{p}-valid_until": (timezone.localdate() + dt.timedelta(days=7)).isoformat(), f"{p}-note": "",
    }
    data.update(values)
    response = staff_client.post(reverse("manager:quote_add", kwargs={"item_pk": item.pk}), data)
    assert response.status_code == 302
    quote = Quote.objects.get()
    assert (quote.part_number, quote.brand_name, quote.kind) == ("339101", "KYB", "analog")
    assert (quote.cost, quote.currency) == (Decimal("62.50"), "USD")
    assert (quote.lead_time_min, quote.lead_time_max) == (5, 7)
    assert quote.note == ""  # yetkazib beruvchi izohi mijozga ko'rinadigan maydonga tushmaydi


def test_parse_scrubs_customer_data_and_shows_notice(staff_client, inquiry):
    item = inquiry.items.first()
    text = f"{inquiry.customer.name}, +998 90 123 45 67\n48510-60320 Toyota 85$"
    response = staff_client.post(parse_url(item), {"text": text})
    content = response.content.decode()
    assert "123 45 67" not in content and inquiry.customer.name not in content
    assert response.context["scrubbed"]
    assert len(fills(response)) == 1


def test_parse_empty_text_and_bad_prefix(staff_client, inquiry):
    item = inquiry.items.first()
    response = staff_client.post(parse_url(item), {"text": "  "})
    assert response.context["error"]
    response = staff_client.post(parse_url(item), {"text": "48510-60320 85$", "prefix": '"><script>'})
    assert response.context["prefix"] == f"q{item.pk}"


def test_parse_nothing_recognized(staff_client, inquiry):
    item = inquiry.items.first()
    response = staff_client.post(parse_url(item), {"text": "Salom, ertaga yozaman"})
    assert response.status_code == 200
    assert response.context["rows"] == []


def test_parse_requires_staff_and_post(staff_client, inquiry):
    item = inquiry.items.first()
    assert Client().post(parse_url(item), {"text": "x"}).status_code == 302
    assert staff_client.get(parse_url(item)).status_code == 405


def test_catalog_suggestions_view(staff_client, inquiry, catalog_part):
    item = inquiry.items.get(name="Old amortizator")
    item.name = "тормозные колодки"
    item.save(update_fields=["name"])
    response = staff_client.get(
        reverse("manager:assistant_catalog", kwargs={"item_pk": item.pk}), {"prefix": f"q{item.pk}"}
    )
    assert response.status_code == 200
    p = f"q{item.pk}"
    assert fills(response) == [
        {f"{p}-brand_name": "Toyota", f"{p}-part_number": "04465-60320", f"{p}-kind": "original"},
    ]
    assert "Brake pads" in response.content.decode()


def test_usage_page_owner_and_admin_only(staff_client, admin_client_panel):
    AIUsage.objects.create(task=AITask.SUPPLIER_PARSE, model="gpt-6-luna", input_tokens=500, output_tokens=150,
                           estimated_cost_usd=Decimal("0.000125"), success=True, latency_ms=900)
    AIUsage.objects.create(task=AITask.SUPPLIER_PARSE, model="gpt-6-luna", success=False, error="timeout: timeout")
    url = reverse("manager:assistant_usage")
    assert staff_client.get(url).status_code == 403
    response = admin_client_panel.get(url)
    assert response.status_code == 200
    assert response.context["ai"]["calls"] == 2
    assert response.context["by_task"][0]["failed"] == 1
    assert "gpt-6-luna" in response.content.decode()


def test_settings_page_shows_ai_status(admin_client_panel, settings):
    settings.AI_ENABLED = "0"
    response = admin_client_panel.get(reverse("manager:settings"))
    content = response.content.decode()
    assert response.status_code == 200
    assert reverse("manager:assistant_usage") in content
    assert "ai-status" in content


def test_settings_page_ai_enabled(admin_client_panel, settings):
    settings.AI_ENABLED = "1"
    settings.AI_BASE_URL = "https://api.openai.com/v1"
    settings.AI_API_KEY = "sk-secret-value"
    settings.AI_MODEL = "gpt-6-luna"
    content = admin_client_panel.get(reverse("manager:settings")).content.decode()
    assert "gpt-6-luna" in content and "api.openai.com" in content
    assert "sk-secret-value" not in content


def test_ai_usage_admin_registered(admin_client_panel):
    assert AIUsage in admin.site._registry
    AIUsage.objects.create(task=AITask.PART_NORMALIZE, model="m", success=True)
    response = admin_client_panel.get(reverse("admin:assistant_aiusage_changelist"))
    assert response.status_code == 200
    assert admin_client_panel.get(reverse("admin:assistant_aiusage_add")).status_code == 403
