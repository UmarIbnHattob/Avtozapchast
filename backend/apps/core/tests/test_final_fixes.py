"""Yakuniy QA tuzatishlari (2026-12-17): 403 sahifalari, kurs toasti, "To'ladim" xatolari, menejer buyurtmasida bitta asosiy
tugma, olib kelish usuli ikonkasi, ko'plik shakllari, View Transitions opt-in, garaj (JS'siz), mijoz tekshiruvi matnlari."""

import re
from decimal import Decimal

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse
from django.utils import timezone, translation

from apps.core.utils import format_decimal
from apps.inquiries.models import Quote
from apps.orders import services as order_services
from apps.orders.models import Payment, PaymentClaim, PaymentQR
from conftest import make_png

STATIC = settings.BASE_DIR / "static"


@pytest.fixture
def staff_client(client, manager_user):
    client.force_login(manager_user)
    return client


def _order(quoted_inquiry, methods=None):
    quotes = list(Quote.objects.filter(item__inquiry=quoted_inquiry).order_by("id"))
    chosen = [quotes[0], quotes[2]]
    for quote, method in zip(chosen, methods or []):
        quote.shipping_method = method
        quote.shipping_price = 50_000
        quote.save()
    return order_services.confirm_order(order_services.create_order_from_quotes(quoted_inquiry, chosen))


# --- format_decimal (kurs toasti) -----------------------------------------------------------
@pytest.mark.parametrize(
    "value, expected",
    [
        (Decimal("12650.00"), "12\u00a0650"),
        (Decimal("12650.50"), "12\u00a0650.5"),
        (Decimal("1.265E+4"), "12\u00a0650"),
        (Decimal("0.0815"), "0.0815"),
        (Decimal("150"), "150"),
        (None, ""),
    ],
)
def test_format_decimal(value, expected):
    assert format_decimal(value) == expected


@pytest.mark.django_db
def test_rate_saved_toast_has_no_exponent(staff_client):
    response = staff_client.post(
        reverse("manager:rates"),
        {"date": timezone.localdate().isoformat(), "currency": "USD", "rate": "12650"},
        follow=True,
    )
    text = " ".join(str(m) for m in response.context["messages"])
    assert "E+" not in text
    assert "12\u00a0650" in text


# --- 403 ----------------------------------------------------------------------------------------
@pytest.mark.django_db
@pytest.mark.parametrize("name", ["manager:staff", "manager:settings", "manager:payment_qrs", "manager:assistant_usage"])
def test_forbidden_manager_pages_use_panel_shell(staff_client, name):
    response = staff_client.get(reverse(name))
    assert response.status_code == 403
    html = response.content.decode()
    assert "manager-nav" in html  # panel qobig'i (pastki menyu / chap panel)
    assert reverse("manager:dashboard") in html
    assert "403 Forbidden" not in html


@pytest.mark.django_db
def test_forbidden_page_is_translated(staff_client):
    with translation.override("ru"):
        url = reverse("manager:staff")
    html = staff_client.get(url).content.decode()
    assert 'lang="ru"' in html


@pytest.mark.django_db
def test_forbidden_customer_page(rf):
    from django.core.exceptions import PermissionDenied

    from apps.core.views import permission_denied

    request = rf.get("/katalog/")
    request.user = get_user_model()()
    request.customer = None
    request.session = {}
    response = permission_denied(request, PermissionDenied())
    assert response.status_code == 403
    assert "error-page" in response.content.decode()


@pytest.mark.django_db
def test_csrf_failure_page_is_styled(customer):
    client = Client(enforce_csrf_checks=True)
    response = client.post(reverse("orders:lookup"), {"number": "B1", "phone": "+998901234567"})
    assert response.status_code == 403
    html = response.content.decode()
    assert "autozapchast" in html and "data-theme" in html


# --- "To'ladim": xato bo'lsa shaklga qaytadi, toast, tekshiruv atributlari --------------------------
@pytest.mark.django_db
def test_payment_claim_error_anchor_toast_and_summary(client, quoted_inquiry):
    order = _order(quoted_inquiry)
    PaymentQR.objects.create(title="Click", image=make_png("click.png"))
    PaymentQR.objects.create(title="Payme", image=make_png("payme.png"))
    page = client.get(order.get_public_url()).content.decode()
    form = re.search(r'<form[^>]*class="pay-form"[^>]*>', page).group(0)
    assert "#pay-form" in form and "data-validate" in form and "novalidate" in form
    assert 'data-msg-required="' in page  # chek — o'z xabari bilan
    response = client.post(reverse("orders:payment_claim", kwargs={"token": order.token}), {"amount": "100000", "app": "other"})
    assert response.status_code == 400
    html = response.content.decode()
    assert "data-has-errors" in html and "data-error-summary" in html
    assert any(m.level_tag == "error" for m in response.context["messages"])
    assert not PaymentClaim.objects.exists()


# --- Menejer buyurtmasi: ekranda bitta to'q sariq tugma ------------------------------------------
def _primary_buttons(html):
    return re.findall(r'<button class="btn btn-primary[^"]*"[^>]*>(.*?)</button>', html, flags=re.S)


@pytest.mark.django_db
def test_order_detail_single_primary_when_advance_due(staff_client, quoted_inquiry):
    order = _order(quoted_inquiry)
    html = staff_client.get(reverse("manager:order", kwargs={"pk": order.pk})).content.decode()
    detail = html.split('id="sheet-status"')[0]
    primaries = [b for b in _primary_buttons(detail) if "Bekor" not in b]
    assert len(primaries) == 1


@pytest.mark.django_db
def test_order_detail_pending_claim_is_the_primary(staff_client, quoted_inquiry, manager_user):
    order = _order(quoted_inquiry)
    order_services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH, manager_user)
    PaymentClaim.objects.create(order=order, amount=1000)
    PaymentClaim.objects.create(order=order, amount=2000)
    response = staff_client.get(reverse("manager:order", kwargs={"pk": order.pk}))
    assert response.context["primary_action"] == "claim"
    confirm = re.findall(r'class="claim-decide">.*?<button class="btn (btn-\w+) btn-block">', response.content.decode(), flags=re.S)
    assert len(confirm) == 2 and confirm.count("btn-primary") == 1


# --- Mijoz buyurtmasi: olib kelish usuli ikonkasi -----------------------------------------------
@pytest.mark.django_db
def test_customer_order_shipping_icon_follows_method(client, quoted_inquiry):
    order = _order(quoted_inquiry, methods=["sea", "rail"])
    html = client.get(order.get_public_url()).content.decode()
    ship = re.findall(r'class="order-item-ship">.*?#([\w-]+)"', html, flags=re.S)
    assert ship == ["ship", "train-front"]


# --- Bosh sahifa (menejer): ko'plik shakllari ------------------------------------------------------
@pytest.mark.django_db
def test_dashboard_counts_use_plural_phrases(staff_client):
    with translation.override("en"):
        html = staff_client.get(reverse("manager:dashboard")).content.decode()
    assert "<b>0</b> refunds due" in html
    assert re.search(r"\d+ requests?<", html)
    assert re.search(r"30 days<", html)


# --- View Transitions opt-in birinchi uslubda ------------------------------------------------------
@pytest.mark.django_db
def test_view_transition_opt_in_is_inline_first(client, staff_client):
    for html in (client.get("/").content.decode(), staff_client.get(reverse("manager:dashboard")).content.decode()):
        head = html.split("</head>")[0]
        assert "<style>@view-transition{navigation:auto}</style>" in head
        assert head.index("@view-transition") < head.index('rel="stylesheet"')
        assert "{#" not in head and "#}" not in head


# --- Garaj: JS'siz mehmon uchun qo'shish tugmasi yo'q; shakl — mijoz tekshiruvi -----------------
@pytest.mark.django_db
def test_garage_add_is_js_only_for_guests(client):
    html = client.get(reverse("customers:garage")).content.decode()
    assert re.search(r'<details class="garage-add js-only"', html)
    assert re.search(r"<form method=\"post\" data-validate novalidate data-local-garage-form", html)


# --- Mijoz tomonidagi tekshiruv matnlari sahifa tilida ---------------------------------------------
@pytest.mark.django_db
def test_client_validation_messages_in_page_language(client):
    with translation.override("ru"):
        html = client.get(reverse("pages:home")).content.decode()
    root = re.search(r"<html[^>]*>", html).group(0)
    assert 'data-i18n-required="Обязательное поле."' in root
    assert "%(limit_value)s" in root
    assert "data-i18n-form-errors=" in root


# --- CSS: ko'rib chiqilgan tuzatishlar -------------------------------------------------------------
def test_css_regressions_fixed():
    components = (STATIC / "css" / "components.css").read_text(encoding="utf-8")
    site = (STATIC / "css" / "site.css").read_text(encoding="utf-8")
    manager = (STATIC / "css" / "manager.css").read_text(encoding="utf-8")
    nav = re.search(r"\.bottom-nav > a, \.bottom-nav > button \{(.*?)\}", components, flags=re.S).group(1)
    assert "overflow-wrap: anywhere" not in nav and "word-break: keep-all" in nav
    assert ".form-grid > .field, .form-grid > .form-field { margin-bottom: 0; }" in site
    assert "font-variant-numeric: tabular-nums" not in re.search(r"\.pay-ref \{[^}]*\}", site).group(0)
    assert re.search(r"\.part-number \{ font-variant-numeric: normal", components)
    assert "form:first-child:not(:last-child) { flex: none; }" in manager


def test_manager_js_restores_only_locked_buttons_on_bfcache():
    manager = (STATIC / "js" / "manager.js").read_text(encoding="utf-8")
    ui = (STATIC / "js" / "ui.js").read_text(encoding="utf-8")
    assert 'querySelectorAll("button[disabled]")' not in manager
    assert "data-locked" in manager
    assert "if (!e.persisted) return;" in ui and 'all("button[data-locked]")' in ui
