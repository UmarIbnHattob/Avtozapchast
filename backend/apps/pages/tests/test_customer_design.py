"""Dizayn 2-bosqich (mijoz sahifalari): galereya, kategoriya plitkalari, QR to'lov kartasi, qaytarish kartalari,
emoji yo'qligi va eski klass nomlari ishlatilmasligi."""

import json
import re
from pathlib import Path

import pytest
from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from apps.catalog.models import Category
from apps.catalog.tests.test_images import add_image
from apps.orders.models import Order, PaymentQR
from apps.orders.services import confirm_order, create_order_from_quotes
from conftest import make_png

pytestmark = pytest.mark.django_db

TEMPLATES = Path(settings.BASE_DIR) / "templates"
CUSTOMER_DIRS = ("pages", "inquiries", "orders", "catalog", "customers", "telegram_app", "includes")


@pytest.fixture
def order(quoted_inquiry, region):
    items = list(quoted_inquiry.items.all())
    quotes = [items[0].quotes.get(kind="original"), items[1].quotes.get()]
    return confirm_order(create_order_from_quotes(quoted_inquiry, quotes, region=region, city="Yunusobod"))


# --- Qism sahifasi: galereya --------------------------------------------------------------------------


def test_part_gallery_renders_slides_thumbs_and_lightbox(client, catalog_part):
    first = add_image(catalog_part, is_primary=True)
    add_image(catalog_part, sort_order=5)
    html = client.get(catalog_part.get_absolute_url()).content.decode()
    assert "data-gallery" in html and "data-gallery-track" in html
    assert html.count('class="gallery-slide"') == 2
    assert html.count("data-gallery-thumb=") == 2
    assert 'class="lightbox"' in html and "data-lb-track" in html
    # Galereya ma'lumoti JSON da (lightbox uchun): katta o'lcham, WebP + JPEG
    data = json.loads(re.search(r'<script id="part-gallery" type="application/json">(.*?)</script>', html, re.S).group(1))
    assert len(data) == 2 and data[0]["large"]["width"] == 1600
    assert data[0]["large"]["jpg"] == first.large.jpg
    # Birinchi rasm darhol yuklanadi (LCP), keyingilari — kechiktirib; o'lcham atributlari bor (sakrash yo'q)
    assert 'fetchpriority="high"' in html and 'width="1600" height="1200"' in html
    # JS'siz: rasm havolasi katta JPEG ni ochadi
    assert f'href="{first.large.jpg}"' in html


def test_part_without_photos_shows_placeholder_and_no_lightbox(client, catalog_part):
    html = client.get(catalog_part.get_absolute_url()).content.decode()
    assert "part-picture--empty" in html
    assert 'class="lightbox"' not in html and 'id="part-gallery"' not in html
    # Telefon uchun yopishqoq "Shu qismni so'rash" va desktop uchun karta ichidagi tugma
    assert html.count(f"?part={catalog_part.pk}") == 2


def test_part_breadcrumbs_follow_category_tree(client, catalog_part):
    root = Category.objects.create(name="Tormoz tizimi", slug="brakes-t")
    leaf = Category.objects.create(name="Tormoz kolodkalari", slug="brake-pads-t", parent=root)
    catalog_part.category = leaf
    catalog_part.save()
    html = client.get(catalog_part.get_absolute_url()).content.decode()
    crumbs = re.search(r'<ol class="crumbs part-crumbs".*?</ol>', html, re.S).group(0)
    assert crumbs.index("Tormoz tizimi") < crumbs.index("Tormoz kolodkalari") < crumbs.index(catalog_part.name)
    assert root.get_absolute_url().replace("&", "&amp;") in crumbs


# --- Bosh sahifa va katalog: kategoriya plitkalari ------------------------------------------------------


def test_home_category_tiles_with_icons_and_counts(client, catalog_part):
    root = Category.objects.create(name="Filtrlar", slug="filters-t", icon="filter")
    Category.objects.create(name="Bo'sh guruh", slug="empty-t", icon="fan")
    catalog_part.category = root
    catalog_part.save()
    html = client.get("/").content.decode()
    tiles = re.search(r'<ul class="cat-tiles".*?</ul>', html, re.S).group(0)
    assert root.get_absolute_url() in tiles and "#filter" in tiles
    assert "Bo&#x27;sh guruh" in tiles or "Bo'sh guruh" in tiles  # bosh sahifada barcha guruhlar
    assert tiles.count('class="cat-tile-count"') == 1  # soni faqat qismi borlarida


def test_catalog_tree_and_chips_only_groups_with_parts(client, catalog_part):
    root = Category.objects.create(name="Filtrlar", slug="filters-t", icon="filter")
    Category.objects.create(name="Bo'sh guruh", slug="empty-t", icon="fan")
    catalog_part.category = root
    catalog_part.save()
    html = client.get(reverse("catalog:list") + "?all=1").content.decode()
    assert 'class="cat-tree"' in html and 'class="cat-chips"' in html
    assert "Filtrlar" in html and "Bo'sh guruh" not in html and "Bo&#x27;sh guruh" not in html


def test_catalog_empty_state_offers_request(client):
    html = client.get(reverse("catalog:list") + "?q=nothing-here-xyz").content.decode()
    assert 'class="empty-state' in html and reverse("inquiries:create") in html


# --- Buyurtma: QR to'lov kartasi ------------------------------------------------------------------------


def test_order_pay_card_with_qr_sheet(client, order):
    qr = PaymentQR.objects.create(title="Click", provider=PaymentQR.Provider.CLICK, image=make_png("click.png"))
    html = client.get(order.get_public_url()).content.decode()
    assert 'class="card pay-card"' in html
    assert f'data-sheet-open="qr-sheet-{qr.pk}"' in html and f'<dialog class="sheet qr-sheet" id="qr-sheet-{qr.pk}"' in html
    assert f'data-copy-text="{order.advance_amount}"' in html and f'data-copy-text="{order.number}"' in html
    assert "data-tick" not in html  # narx "tiq"i faqat variant tanlash sahifasida
    assert 'class="timeline" data-animate' in html


def test_order_page_cancelled_has_terminal_step(client, order):
    order.status = Order.Status.CANCELLED
    order.save()
    html = client.get(order.get_public_url()).content.decode()
    assert 'class="is-cancelled"' in html
    assert 'class="card pay-card"' not in html


def test_request_page_option_cards_and_totals(client, quoted_inquiry):
    html = client.get(quoted_inquiry.get_public_url()).content.decode()
    assert 'class="option-card' in html and 'class="radio-dot"' in html
    assert 'class="sticky-bar totals-panel"' in html
    for attr in ("data-goods-total", "data-shipping-total", "data-total", "data-advance"):
        assert f"{attr} data-tick" in html


# --- Qaytarish: telefonda jadval emas, kartalar ---------------------------------------------------------


def test_return_page_uses_cards_not_table(client, order):
    order.status = Order.Status.COMPLETED
    order.handed_over_at = timezone.localdate()
    order.save()
    html = client.get(reverse("orders:return", kwargs={"token": order.token})).content.decode()
    assert 'class="refund-card' in html
    assert "<table" not in html.split('<main id="main"')[1].split("</main>")[0]
    assert 'class="radio-list"' in html  # uzun yorliqli sabablar ustma-ust


# --- Kirish va kabinet ----------------------------------------------------------------------------------


def test_login_code_step_has_otp_boxes(client):
    session = client.session
    session["login_phone"] = "+998901234567"
    session.save()
    html = client.get(reverse("customers:login")).content.decode()
    assert 'data-otp="id_code"' in html and html.count('inputmode="numeric" pattern="[0-9]*"') == 6
    assert "data-resend-timer" in html


def test_cabinet_theme_and_language_controls(client, customer):
    session = client.session
    session["customer_id"] = customer.pk
    session.save()
    html = client.get(reverse("customers:cabinet")).content.decode()
    for value in ("dark", "light", "system"):
        assert f'data-theme-set="{value}"' in html
    assert 'class="segmented lang-seg"' in html


# --- Umumiy: emoji va eski klasslar ---------------------------------------------------------------------

EMOJI = re.compile("[\u2600-\u27bf\U0001f300-\U0001faff\ufe0f]")
LEGACY = {"btn-accent", "btn-outline", "btn-link", "alert", "alert-success", "alert-info", "alert-warning", "alert-error",
          "notice", "form-field", "totals-bar", "kv", "quote", "quote-list", "quote-price", "wizard-progress", "vehicle-item"}


def _classes(text):
    for value in re.findall(r'class="([^"]*)"', re.sub(r"\{[{%].*?[%}]\}", " ", text)):
        yield from value.split()


def test_customer_templates_have_no_emoji_or_legacy_classes():
    problems = []
    for folder in CUSTOMER_DIRS:
        for path in (TEMPLATES / folder).rglob("*.html"):
            text = path.read_text(encoding="utf-8")
            if EMOJI.search(text.replace("✓", "")):
                problems.append(f"emoji: {path.name}")
            old = LEGACY.intersection(_classes(text))
            if old:
                problems.append(f"legacy: {path.name} {sorted(old)}")
    assert not problems, problems


def test_home_delivery_copy_does_not_hardcode_region_count(client, region):
    html = client.get("/en/").content.decode()
    assert "Delivery to all regions of Uzbekistan by taxi or courier" in html
