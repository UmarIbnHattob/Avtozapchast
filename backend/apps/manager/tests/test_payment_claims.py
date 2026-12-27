"""Menejer paneli: QR to'lov xabarlarini tasdiqlash / rad etish, cheklarni ko'rish va QR kodlarni boshqarish."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone, translation

from apps.inquiries.models import Quote
from apps.orders import services as order_services
from apps.orders.models import Order, Payment, PaymentClaim, PaymentQR
from conftest import make_png

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _default_language():
    translation.activate("uz")
    yield
    translation.activate("uz")


@pytest.fixture
def staff_client(client, manager_user):
    client.force_login(manager_user)
    return client


@pytest.fixture
def owner_client(client, django_user_model):
    owner = django_user_model.objects.create_user(
        username="ega", password="Parol-12345", role="owner", is_staff=True
    )
    client.force_login(owner)
    return client


@pytest.fixture
def order(quoted_inquiry):
    quotes = list(Quote.objects.filter(item__inquiry=quoted_inquiry).order_by("id"))
    return order_services.confirm_order(order_services.create_order_from_quotes(quoted_inquiry, [quotes[0], quotes[2]]))


@pytest.fixture
def qr(db):
    return PaymentQR.objects.create(title="Payme", provider=PaymentQR.Provider.PAYME, image=make_png("payme.png"))


def _claim(order, amount, qr=None, receipt=True):
    return PaymentClaim.objects.create(
        order=order, amount=amount, qr=qr, method=qr.payment_method if qr else Payment.Method.CARD_TRANSFER,
        receipt=make_png("chek.png") if receipt else "",
    )


def _confirm_url(claim):
    return reverse("manager:payment_claim_confirm", kwargs={"pk": claim.pk})


def _reject_url(claim):
    return reverse("manager:payment_claim_reject", kwargs={"pk": claim.pk})


def _messages(response):
    return [str(m) for m in response.context["messages"]]


# --- Tasdiqlash -----------------------------------------------------------------------------------


def test_confirm_claim_records_advance_and_confirms_advance(staff_client, order, qr, manager_user):
    claim = _claim(order, order.advance_amount, qr)
    response = staff_client.post(_confirm_url(claim), {"amount": f"{order.advance_amount:,}".replace(",", " "),
                                                      "confirm_advance": "on"})
    assert response.status_code == 302 and response["Location"].endswith("#payments")
    claim.refresh_from_db()
    payment = claim.payment
    assert claim.status == PaymentClaim.Status.CONFIRMED and claim.decided_by == manager_user
    assert payment.status == Payment.Status.CONFIRMED and payment.kind == Payment.Kind.ADVANCE
    assert payment.method == Payment.Method.PAYME and payment.amount == order.advance_amount
    assert payment.created_by == manager_user and payment.paid_at == timezone.localdate(claim.created_at)
    order.refresh_from_db()
    assert order.amount_paid == order.advance_amount
    assert order.status == Order.Status.ADVANCE_RECEIVED and order.expected_to


def test_confirm_without_advance_checkbox_offers_confirmation(staff_client, order):
    claim = _claim(order, order.advance_amount)
    response = staff_client.post(_confirm_url(claim), {"amount": order.advance_amount}, follow=True)
    order.refresh_from_db()
    assert order.status == Order.Status.AWAITING_ADVANCE and order.advance_due == 0
    expected = translation.gettext("The advance is paid in full — confirm the advance payment to start the order.")
    assert expected in _messages(response)


def test_partial_claim_keeps_awaiting_advance(staff_client, order):
    claim = _claim(order, 1_000_000)
    response = staff_client.post(_confirm_url(claim), {"amount": 1_000_000, "confirm_advance": "on"}, follow=True)
    order.refresh_from_db()
    assert order.status == Order.Status.AWAITING_ADVANCE
    assert order.amount_paid == 1_000_000 and order.advance_due == order.advance_amount - 1_000_000
    assert any("1 000 000" in m.replace("\xa0", " ") or str(order.advance_due) in m for m in _messages(response))


def test_confirm_with_corrected_amount(staff_client, order):
    claim = _claim(order, 1_000_000)
    staff_client.post(_confirm_url(claim), {"amount": "900 000"})
    claim.refresh_from_db()
    assert claim.amount == 1_000_000 and claim.payment.amount == 900_000
    order.refresh_from_db()
    assert order.amount_paid == 900_000


def test_confirm_remaining_payment(staff_client, order, manager_user):
    order_services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH)
    order_services.confirm_advance(order, manager_user)
    order_services.change_status(order, Order.Status.ORDERED_ABROAD, manager_user)
    order_services.change_status(order, Order.Status.ARRIVED, manager_user)
    order.refresh_from_db()
    claim = _claim(order, order.balance_due)
    staff_client.post(_confirm_url(claim), {"amount": order.balance_due})
    claim.refresh_from_db()
    assert claim.payment.kind == Payment.Kind.REMAINING
    order.refresh_from_db()
    assert order.balance_due == 0


def test_confirm_overpayment_guard(staff_client, order):
    claim = _claim(order, order.total + 5_000)
    response = staff_client.post(_confirm_url(claim), {"amount": order.total + 5_000}, follow=True)
    claim.refresh_from_db()
    assert claim.status == PaymentClaim.Status.PENDING and not Payment.objects.exists()
    assert response.status_code == 200
    staff_client.post(_confirm_url(claim), {"amount": order.total + 5_000, "allow_overpayment": "on"})
    claim.refresh_from_db()
    assert claim.status == PaymentClaim.Status.CONFIRMED and claim.payment.amount == order.total + 5_000


def test_confirm_on_closed_order_fails(staff_client, order):
    claim = _claim(order, 1_000_000)
    Order.objects.filter(pk=order.pk).update(status=Order.Status.CANCELLED)
    staff_client.post(_confirm_url(claim), {"amount": 1_000_000})
    claim.refresh_from_db()
    assert claim.status == PaymentClaim.Status.PENDING and not Payment.objects.exists()


def test_decided_claim_cannot_be_decided_again(staff_client, order):
    claim = _claim(order, 1_000_000)
    staff_client.post(_confirm_url(claim), {"amount": 1_000_000})
    staff_client.post(_confirm_url(claim), {"amount": 1_000_000})
    staff_client.post(_reject_url(claim), {"reason": "Xato"})
    claim.refresh_from_db()
    assert claim.status == PaymentClaim.Status.CONFIRMED
    assert Payment.objects.count() == 1


def test_confirm_invalid_amount(staff_client, order):
    claim = _claim(order, 1_000_000)
    staff_client.post(_confirm_url(claim), {"amount": "0"})
    claim.refresh_from_db()
    assert claim.status == PaymentClaim.Status.PENDING


def test_confirm_from_list_returns_to_list(staff_client, order):
    claim = _claim(order, 1_000_000)
    response = staff_client.post(_confirm_url(claim), {"amount": 1_000_000, "next": "list"})
    assert response["Location"] == reverse("manager:payment_claims")


# --- Rad etish ------------------------------------------------------------------------------------


def test_reject_claim_requires_reason(staff_client, order):
    claim = _claim(order, 1_000_000)
    staff_client.post(_reject_url(claim), {"reason": "  "})
    claim.refresh_from_db()
    assert claim.status == PaymentClaim.Status.PENDING
    staff_client.post(_reject_url(claim), {"reason": "Pul tushmadi"})
    claim.refresh_from_db()
    assert claim.status == PaymentClaim.Status.REJECTED and claim.reject_reason == "Pul tushmadi"
    assert claim.decided_at is not None and not Payment.objects.exists()


def test_reject_notifies_customer(staff_client, order, monkeypatch):
    from apps.notifications import services as notify

    calls = []
    monkeypatch.setattr(notify, "payment_claim_rejected", lambda c: calls.append(c.pk))
    claim = _claim(order, 1_000_000)
    staff_client.post(_reject_url(claim), {"reason": "Pul tushmadi"})
    assert calls == [claim.pk]


def test_confirm_notifies_customer(staff_client, order, monkeypatch):
    from apps.notifications import services as notify

    calls = []
    monkeypatch.setattr(notify, "payment_claim_confirmed", lambda c: calls.append(c.pk))
    claim = _claim(order, 1_000_000)
    staff_client.post(_confirm_url(claim), {"amount": 1_000_000})
    assert calls == [claim.pk]


# --- Huquqlar ---------------------------------------------------------------------------------------


def test_claim_actions_require_staff(client, order, manager_user, django_user_model):
    claim = _claim(order, 1_000_000)
    assert client.post(_confirm_url(claim), {"amount": 1_000_000}).status_code == 302
    assert client.get(reverse("manager:payment_claims")).status_code == 302
    user = django_user_model.objects.create_user(username="oddiy", password="Parol-12345")
    client.force_login(user)
    client.post(_confirm_url(claim), {"amount": 1_000_000})
    client.post(_reject_url(claim), {"reason": "x"})
    claim.refresh_from_db()
    assert claim.status == PaymentClaim.Status.PENDING
    # GET bilan amal bajarilmaydi
    client.force_login(manager_user)
    assert client.get(_confirm_url(claim)).status_code == 405


def test_receipt_private_access(client, order, manager_user, django_user_model):
    claim = _claim(order, 1_000_000)
    url = reverse("manager:private_file", kwargs={"kind": "receipt", "pk": claim.pk})
    assert client.get(url).status_code == 302
    client.force_login(django_user_model.objects.create_user(username="oddiy", password="Parol-12345"))
    assert client.get(url).status_code == 302
    client.force_login(manager_user)
    response = client.get(url)
    assert response.status_code == 200 and response["Content-Type"] == "image/png"
    assert "private" in response["Cache-Control"]
    # Chek ochiq media papkasida emas — yopiq saqlash joyida
    from django.conf import settings

    assert not claim.receipt.path.startswith(str(settings.MEDIA_ROOT))
    no_receipt = _claim(order, 2_000, receipt=False)
    assert client.get(reverse("manager:private_file", kwargs={"kind": "receipt", "pk": no_receipt.pk})).status_code == 404


# --- Sahifalar ---------------------------------------------------------------------------------------


def test_dashboard_and_list_show_pending_claims(staff_client, order):
    claim = _claim(order, 1_000_000)
    rejected = _claim(order, 500_000)
    PaymentClaim.objects.filter(pk=rejected.pk).update(status=PaymentClaim.Status.REJECTED)
    response = staff_client.get(reverse("manager:dashboard"))
    assert response.context["claims_pending"] == 1
    assert reverse("manager:payment_claims") in response.content.decode()
    html = staff_client.get(reverse("manager:payment_claims")).content.decode()
    assert order.number in html and _confirm_url(claim) in html


def test_order_detail_shows_claim_with_receipt(staff_client, order):
    claim = _claim(order, 1_000_000)
    html = staff_client.get(reverse("manager:order", kwargs={"pk": order.pk})).content.decode()
    assert reverse("manager:private_file", kwargs={"kind": "receipt", "pk": claim.pk}) in html
    assert _confirm_url(claim) in html and _reject_url(claim) in html
    assert 'name="confirm_advance"' in html


# --- QR kodlar (barcha xodimlar) ----------------------------------------------------------------------


def test_qr_pages_open_to_manager(staff_client):
    assert staff_client.get(reverse("manager:payment_qrs")).status_code == 200


def test_owner_manages_qr_codes(owner_client):
    url = reverse("manager:payment_qrs")
    assert owner_client.get(url).status_code == 200
    response = owner_client.post(url, {
        "provider": "click", "title_uz": "Click", "title_ru": "", "image": make_png("click.png"),
        "recipient_name": "AUTOZAPCHAST", "card_number": "", "note_uz": "Do'kon nomi: AUTOZAPCHAST",
        "sort_order": "1", "is_active": "on",
    })
    assert response.status_code == 302
    qr = PaymentQR.objects.get()
    assert qr.title == "Click" and qr.is_active and qr.payment_method == Payment.Method.CLICK
    old_name, storage = qr.image.name, qr.image.storage
    assert storage.exists(old_name)
    # Tahrirlash: yangi rasm — eskisi o'chiriladi
    edit = reverse("manager:payment_qr_edit", kwargs={"pk": qr.pk})
    assert owner_client.get(edit).status_code == 200
    owner_client.post(edit, {"provider": "click", "title_uz": "Click Up", "image": make_png("new.png"), "sort_order": "2"})
    qr.refresh_from_db()
    assert qr.title == "Click Up" and not qr.is_active and qr.image.name != old_name
    assert not storage.exists(old_name)
    # O'chirish
    owner_client.post(reverse("manager:payment_qr_delete", kwargs={"pk": qr.pk}))
    assert not PaymentQR.objects.exists() and not storage.exists(qr.image.name)


def test_owner_adds_card_without_qr_image(owner_client):
    url = reverse("manager:payment_qrs")
    data = {"provider": "bank", "title_uz": "Bank kartasi", "sort_order": "0", "is_active": "on"}
    assert owner_client.post(url, data).status_code == 400  # rasm ham, karta raqami ham yo'q
    assert owner_client.post(url, data | {"card_number": "8600 0000 0000 0000"}).status_code == 302
    card = PaymentQR.objects.get()
    assert not card.image and owner_client.get(url).status_code == 200
    edit = reverse("manager:payment_qr_edit", kwargs={"pk": card.pk})
    assert owner_client.get(edit).status_code == 200
    # QR qo'shib, keyin olib tashlash: fayl o'chadi, karta qoladi
    owner_client.post(edit, data | {"card_number": "8600 0000 0000 0000", "image": make_png("a.png")})
    card.refresh_from_db()
    name, storage = card.image.name, card.image.storage
    assert name and storage.exists(name)
    owner_client.post(edit, data | {"card_number": "8600 0000 0000 0000", "image-clear": "on"})
    card.refresh_from_db()
    assert not card.image and not storage.exists(name)
    owner_client.post(reverse("manager:payment_qr_delete", kwargs={"pk": card.pk}))
    assert not PaymentQR.objects.exists()


@pytest.mark.parametrize("content", [
    b'<svg xmlns="http://www.w3.org/2000/svg"><script>x</script></svg>',
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><rect width="1" height="1"/></svg>',
])
def test_qr_upload_rejects_svg(owner_client, content):
    """SVG QR umuman qabul qilinmaydi (skriptsizi ham) — faqat PNG / JPG / WEBP."""
    svg = SimpleUploadedFile("qr.svg", content)
    response = owner_client.post(reverse("manager:payment_qrs"), {
        "provider": "payme", "title_uz": "Payme", "image": svg, "sort_order": "0",
    })
    assert response.status_code == 400 and not PaymentQR.objects.exists()


def test_settings_page_has_receipt_setting(owner_client):
    html = owner_client.get(reverse("manager:settings")).content.decode()
    assert 'name="payment_receipt_required"' in html
