import pytest
from django.core.management import call_command
from django.urls import reverse

from apps.pages.models import Page

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _default_language():
    """Oldingi so'rov faollashtirgan til reverse() natijasiga ta'sir qilmasin."""
    from django.utils import translation

    translation.activate("uz")
    yield
    translation.activate("uz")


@pytest.mark.parametrize("prefix", ["", "/uz-cyrl", "/ru", "/en"])
def test_home_renders_in_all_languages(client, prefix):
    response = client.get(f"{prefix}/")
    assert response.status_code == 200
    html = response.content.decode()
    assert 'hreflang="x-default"' in html
    assert 'hreflang="uz-Cyrl"' in html
    assert 'rel="canonical"' in html


def test_html_lang_attribute(client):
    assert '<html lang="ru"' in client.get("/ru/").content.decode()
    assert '<html lang="uz-Cyrl"' in client.get("/uz-cyrl/").content.decode()
    assert '<html lang="uz"' in client.get("/").content.decode()


def test_home_shows_business_numbers_from_settings(client):
    from apps.core.models import BusinessSettings

    biz = BusinessSettings.get()
    biz.advance_percent_low = 35
    biz.lead_time_max_days = 25
    biz.save()
    html = client.get("/en/").content.decode()
    assert "35%" in html
    assert "25" in html


def test_home_lists_catalog_parts(client, catalog_part):
    html = client.get("/").content.decode()
    assert catalog_part.name in html
    assert catalog_part.get_absolute_url() in html  # butun karta qism sahifasiga olib boradi


@pytest.mark.parametrize("name", ["pages:delivery", "pages:payment", "pages:returns", "pages:contacts"])
def test_info_pages(client, name):
    response = client.get(reverse(name))
    assert response.status_code == 200


def test_payment_example_uses_settings(client):
    response = client.get("/en" + reverse("pages:payment"))
    example = response.context["example"]
    # docs/03: 10 000 000, 30% = 3 000 000, yo'lkira 500 000, 20% = 2 000 000 → 500 000
    assert example["advance"] == 3_000_000
    assert example["commission"] == 2_000_000
    assert example["refund"] == 500_000


def test_delivery_lists_regions(client, region):
    html = client.get(reverse("pages:delivery")).content.decode()
    assert region.name in html


def test_page_render_with_draft_notice(client):
    call_command("seed_pages")
    page = Page.objects.get(slug="privacy")
    response = client.get(reverse("pages:page", kwargs={"slug": "privacy"}))
    assert response.status_code == 200
    html = response.content.decode()
    assert page.title in html
    assert 'class="banner banner-warning" role="note"' in html and "⚠" not in html  # emoji o'rniga ikonka
    response = client.get("/ru" + reverse("pages:page", kwargs={"slug": "oferta"}))
    assert "Публичная оферта" in response.content.decode()


def test_seed_pages_does_not_overwrite(client):
    call_command("seed_pages")
    Page.objects.filter(slug="privacy").update(title_uz="O'zgartirilgan")
    call_command("seed_pages")
    assert Page.objects.get(slug="privacy").title_uz == "O'zgartirilgan"
    call_command("seed_pages", force=True)
    assert Page.objects.get(slug="privacy").title_uz == "Maxfiylik siyosati"


def test_unpublished_page_404(client):
    Page.objects.create(slug="hidden", title="Hidden", body="x", is_published=False)
    assert client.get(reverse("pages:page", kwargs={"slug": "hidden"})).status_code == 404


def test_page_without_draft_notice(client):
    Page.objects.create(slug="about", title="About", body="## Head\n\nText\n\n- a\n- b", is_draft_notice=False)
    html = client.get(reverse("pages:page", kwargs={"slug": "about"})).content.decode()
    assert "⚠️" not in html
    assert "<h2>Head</h2>" in html
    assert "<li>a</li>" in html


def test_sitemap(client, catalog_part):
    call_command("seed_pages")
    response = client.get("/sitemap.xml")
    assert response.status_code == 200
    xml = response.content.decode()
    assert catalog_part.get_absolute_url() in xml
    assert "/ru/" in xml
    assert 'hreflang="x-default"' in xml
    assert "/sahifa/privacy/" in xml


def test_robots(client):
    response = client.get("/robots.txt")
    assert response.status_code == 200
    text = response.content.decode()
    assert "Disallow: /manager/" in text
    assert "Disallow: /admin/" in text
    assert "Disallow: /buyurtma/" in text
    assert "Disallow: /sorov/" in text
    assert "Sitemap:" in text


def test_404_page(client):
    response = client.get("/yoq-sahifa/")
    assert response.status_code == 404


def test_500_template_renders_without_context():
    from django.template.loader import render_to_string

    html = render_to_string("500.html")
    assert "autozapchast.uz" in html


def test_returns_page_example_follows_commission_base(client):
    from apps.core.models import BusinessSettings
    from apps.core.utils import format_amount

    html = client.get(reverse("pages:returns")).content.decode()
    # 20% × 10 000 000 = 2 000 000: 2 000 000 lik qism → 0, 5 000 000 lik qism → 3 000 000
    assert format_amount(3_000_000) in html
    assert format_amount(10_000_000) in html

    biz = BusinessSettings.get()
    biz.return_commission_base = BusinessSettings.ReturnCommissionBase.ITEM
    biz.save()
    html = client.get(reverse("pages:returns")).content.decode()
    # qism narxidan: 2 000 000 → 1 600 000, 5 000 000 → 4 000 000
    assert format_amount(1_600_000) in html and format_amount(4_000_000) in html
    assert format_amount(3_000_000) not in html
