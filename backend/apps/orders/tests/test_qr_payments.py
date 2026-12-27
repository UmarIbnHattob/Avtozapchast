"""Statik QR orqali to'lov: QR modeli, mijoz sahifasi (to'lov kartasi, "To'ladim" xabari), xabarlar va tozalash."""

import datetime as dt

import pytest
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone, translation

from apps.core.models import BusinessSettings
from apps.core.utils import format_amount
from apps.notifications import services as notify
from apps.orders import payments
from apps.orders import services as order_services
from apps.orders.models import Order, Payment, PaymentClaim, PaymentQR, validate_qr_image
from conftest import make_png

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _default_language():
    translation.activate("uz")
    yield
    translation.activate("uz")


@pytest.fixture
def order(quoted_inquiry, region):
    items = list(quoted_inquiry.items.all())
    quotes = [items[0].quotes.get(kind="original"), items[1].quotes.get()]
    return order_services.confirm_order(
        order_services.create_order_from_quotes(quoted_inquiry, quotes, region=region, city="Yunusobod")
    )


@pytest.fixture
def qr(db):
    return PaymentQR.objects.create(
        title="Click", provider=PaymentQR.Provider.CLICK, image=make_png("click.png"),
        recipient_name="AUTOZAPCHAST MCHJ", card_number="8600 **** **** 1234",
    )


@pytest.fixture
def sent(monkeypatch, settings):
    settings.SITE_URL = "https://autozapchast.uz"
    calls = {"telegram": [], "sms": []}
    monkeypatch.setattr(notify, "_enqueue_telegram", lambda chat, text, buttons=None: calls["telegram"].append((chat, text, buttons)))
    monkeypatch.setattr(notify, "_enqueue_sms", lambda phone, text: calls["sms"].append((phone, text)))
    return calls


def _claim_url(order):
    return reverse("orders:payment_claim", kwargs={"token": order.token})


def _post_claim(client, order, amount, app="", receipt=True, comment="", **extra):
    data = {"amount": str(amount), "app": app or "other", "comment": comment}
    if receipt:
        data["receipt"] = make_png("chek.png")
    return client.post(_claim_url(order), data, **extra)


def _arrive(order, user=None):
    """Oldindan to'lov tasdiqlangan va qism yetib kelgan buyurtma (qolgan to'lov kutilmoqda)."""
    order_services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH, user)
    order_services.confirm_advance(order, user)
    order_services.change_status(order, Order.Status.ORDERED_ABROAD, user)
    order_services.change_status(order, Order.Status.ARRIVED, user)
    order.refresh_from_db()
    return order


# --- QR modeli -----------------------------------------------------------------------------


def _raster(name, fmt):
    import io

    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), (0, 0, 0)).save(buffer, format=fmt)
    return SimpleUploadedFile(name, buffer.getvalue())


def test_qr_image_validation_accepts_raster_images():
    validate_qr_image(make_png("qr.png"))
    validate_qr_image(_raster("qr.jpg", "JPEG"))
    validate_qr_image(_raster("qr.jpeg", "JPEG"))
    validate_qr_image(_raster("qr.webp", "WEBP"))


SAFE_SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>'


@pytest.mark.parametrize("name,content", [
    # SVG umuman qabul qilinmaydi — "xavfsiz" ko'ringani ham (QA: nom fazosi, entity, XHTML aylanib o'tishlari)
    ("qr.svg", SAFE_SVG),
    ("qr.svg", b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'),
    ("qr.svg", b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:s="http://www.w3.org/2000/svg">'
               b'<s:script>alert(document.domain)</s:script></svg>'),
    ("qr.svg", b'<!DOCTYPE svg [<!ENTITY x "&#60;script&#62;alert(1)&#60;/script&#62;">]>'
               b'<svg xmlns="http://www.w3.org/2000/svg">&x;</svg>'),
    ("qr.png", SAFE_SVG),  # SVG ".png" nomi bilan
    ("qr.svg", b"<html>not svg</html>"),
    ("qr.png", b"not an image"),
    ("qr.gif", b"GIF89a"),
    ("qr.png", None),  # haqiqiy GIF ".png" nomi bilan — format ham tekshiriladi
    ("qr.txt", b"hello"),
])
def test_qr_image_validation_rejects_bad_files(name, content):
    upload = _raster(name, "GIF") if content is None else SimpleUploadedFile(name, content)
    with pytest.raises(ValidationError):
        validate_qr_image(upload)


def test_qr_image_too_large(settings):
    settings.UPLOAD_MAX_IMAGE_MB = 0
    with pytest.raises(ValidationError):
        validate_qr_image(make_png("qr.png"))


def test_qr_payment_method_and_translation(qr):
    assert qr.payment_method == Payment.Method.CLICK
    bank = PaymentQR(title="Bank kartasi", provider=PaymentQR.Provider.BANK)
    assert bank.payment_method == Payment.Method.CARD_TRANSFER
    qr.title_ru = "Click (RU)"
    qr.save()
    with translation.override("ru"):
        assert PaymentQR.objects.get(pk=qr.pk).title == "Click (RU)"
    with translation.override("en"):  # bo'sh tarjima — o'zbekcha
        assert PaymentQR.objects.get(pk=qr.pk).title == "Click"


def test_qr_admin_pages(admin_client, qr):
    # Ro'yxatlar menejer panelining o'z sahifasida ochiladi (bitta panel)
    assert admin_client.get(reverse("admin:orders_paymentqr_changelist")).url == reverse("manager:payment_qrs")
    assert admin_client.get(reverse("admin:orders_paymentqr_change", args=[qr.pk])).status_code == 200
    assert admin_client.get(reverse("admin:orders_paymentclaim_changelist")).url == reverse("manager:payment_claims")


def test_claim_admin_shows_receipt_link(admin_client, order):
    claim = PaymentClaim.objects.create(order=order, amount=1000, receipt=make_png())
    html = admin_client.get(reverse("admin:orders_paymentclaim_change", args=[claim.pk])).content.decode()
    assert reverse("manager:private_file", kwargs={"kind": "receipt", "pk": claim.pk}) in html


# --- Qachon to'lov kutiladi -------------------------------------------------------------------


def test_payment_due_rules(order, manager_user):
    due = payments.payment_due(order)
    assert due.is_advance and due.amount == order.advance_amount == due.to_pay
    assert due.max_claim == order.total
    PaymentClaim.objects.create(order=order, amount=1_000_000)
    due = payments.payment_due(order)
    assert due.pending == 1_000_000 and due.to_pay == order.advance_amount - 1_000_000
    assert due.max_claim == order.total - 1_000_000
    # Kutilayotgan xabar to'langan hisoblanmaydi
    assert order.amount_paid == 0 and order.advance_due == order.advance_amount
    # Oldindan to'lov tasdiqlangan, qism yo'lda — to'lov kutilmaydi
    PaymentClaim.objects.all().delete()
    order_services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH)
    order_services.confirm_advance(order, manager_user)
    order.refresh_from_db()
    assert payments.payment_due(order) is None
    order_services.change_status(order, Order.Status.ORDERED_ABROAD, manager_user)
    order_services.change_status(order, Order.Status.ARRIVED, manager_user)
    order.refresh_from_db()
    due = payments.payment_due(order)
    assert due.kind == Payment.Kind.REMAINING and due.amount == order.balance_due > 0


def test_payment_due_none_for_closed_or_paid(order):
    Order.objects.filter(pk=order.pk).update(status=Order.Status.CANCELLED)
    order.refresh_from_db()
    assert payments.payment_due(order) is None


# --- Mijoz sahifasi ------------------------------------------------------------------------------


def test_order_page_shows_pay_card_with_amount_and_qrs(client, order, qr):
    PaymentQR.objects.create(title="Yashirin", image=make_png("x.png"), is_active=False)
    response = client.get(order.get_public_url())
    html = response.content.decode()
    assert response.status_code == 200
    assert response.context["due"].to_pay == order.advance_amount
    assert format_amount(order.advance_amount) in html
    # Nusxa olish: faqat raqamlar
    assert f'data-copy-text="{order.advance_amount}"' in html
    assert f'data-copy-text="{order.number}"' in html
    assert qr.image.url in html and "8600 **** **** 1234" in html
    assert "Yashirin" not in html
    assert _claim_url(order) in html
    assert 'enctype="multipart/form-data"' in html
    assert "js/payment.js" in html


def test_order_page_shows_card_without_qr_image(client, order):
    """Faqat karta raqami kiritilgan: rasm yo'q, raqam nusxalanadi, qadamlar karta haqida."""
    card = PaymentQR.objects.create(
        title="Bank kartasi", provider=PaymentQR.Provider.BANK, card_number="8600 0000 0000 0000", recipient_name="Test Egasi"
    )
    for lang in ("uz", "uz-cyrl", "ru", "en"):
        with translation.override(lang):
            response = client.get(order.get_public_url())
            step = translation.gettext("Transfer the money to the card number above from your payment or bank app.")
        html = response.content.decode()
        assert response.status_code == 200 and step in html
        assert "8600 0000 0000 0000" in html and "Test Egasi" in html
        assert 'data-copy-text="8600000000000000"' in html
        assert "pay-qrs" not in html and "qr-sheet" not in html
    # Mijoz to'lov xabarida shu kartani tanlay oladi
    assert _post_claim(client, order, order.advance_amount, app=str(card.pk)).status_code == 302
    claim = PaymentClaim.objects.get()
    assert claim.qr == card and claim.method == Payment.Method.CARD_TRANSFER


def test_order_page_shows_qr_and_card_together(client, order, qr):
    PaymentQR.objects.create(title="Karta", provider=PaymentQR.Provider.BANK, card_number="8600 **** **** 5678")
    html = client.get(order.get_public_url()).content.decode()
    assert qr.image.url in html and "8600 **** **** 5678" in html
    assert "8600********5678" not in html  # niqoblangan raqamni nusxalash tugmasi yo'q
    assert translation.gettext("Scan the QR code in your payment app or transfer the money to the card number above.") in html


def test_payment_details_need_image_or_card():
    with pytest.raises(ValidationError) as exc:
        PaymentQR(title="Bo'sh", provider=PaymentQR.Provider.BANK).full_clean()
    assert "card_number" in exc.value.message_dict
    PaymentQR(title="Karta", provider=PaymentQR.Provider.BANK, card_number="8600 0000 0000 0000").full_clean()


def test_order_page_without_qrs_falls_back_to_instructions(client, order):
    biz = BusinessSettings.get()
    biz.payment_instructions = "Karta: 8600 0000 0000 0000"
    biz.save()
    html = client.get(order.get_public_url()).content.decode()
    assert "8600 0000 0000 0000" in html
    assert _claim_url(order) in html  # chekni baribir yuborish mumkin


def test_order_page_hides_pay_card_when_nothing_due(client, order, qr, manager_user):
    order_services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH)
    order_services.confirm_advance(order, manager_user)
    html = client.get(order.get_public_url()).content.decode()
    assert _claim_url(order) not in html
    assert qr.image.url not in html
    assert "js/payment.js" not in html


def test_order_page_shows_remaining_payment_after_arrival(client, order, qr, manager_user):
    order = _arrive(order, manager_user)
    response = client.get(order.get_public_url())
    html = response.content.decode()
    assert response.context["due"].kind == Payment.Kind.REMAINING
    assert f'data-copy-text="{order.balance_due}"' in html
    assert qr.image.url in html


# --- "To'ladim" xabari ------------------------------------------------------------------------


def test_claim_created_and_not_counted_as_paid(client, order, qr, sent, manager_user, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        response = _post_claim(client, order, "3 060 000 so'm", app=str(qr.pk), comment="Xotinimning kartasidan")
    assert response.status_code == 302 and response["Location"].endswith("#pay")
    claim = PaymentClaim.objects.get()
    assert claim.amount == 3_060_000 == order.advance_amount
    assert claim.status == PaymentClaim.Status.PENDING
    assert claim.qr == qr and claim.method == Payment.Method.CLICK
    assert claim.comment == "Xotinimning kartasidan"
    # Chek yopiq joyda, tasodifiy nom bilan
    assert claim.receipt.name.startswith("receipts/") and "chek" not in claim.receipt.name
    assert claim.receipt.storage.exists(claim.receipt.name)
    order.refresh_from_db()
    assert order.amount_paid == 0 and order.advance_due == order.advance_amount
    assert not Payment.objects.exists()
    # Menejerga Telegram xabari: summa, raqam, ilova, panel va chek havolalari
    chat, text, buttons = sent["telegram"][0]
    assert chat == manager_user.telegram_id
    assert order.number in text and "3 060 000" in text.replace("\xa0", " ") and "Click" in text
    urls = [b["url"] for row in buttons for b in row]
    assert "https://autozapchast.uz" + order.get_manager_url() + "#payments" in urls
    assert "https://autozapchast.uz" + reverse("manager:private_file", kwargs={"kind": "receipt", "pk": claim.pk}) in urls
    # Sahifada "Tasdiqlash kutilmoqda" holati, to'lov kartasidagi summa yashiriladi
    page = client.get(order.get_public_url())
    assert page.context["pending_claims"] == [claim]
    assert page.context["due"].to_pay == 0
    assert f'data-copy-text="{order.advance_amount}"' not in page.content.decode()


def test_claim_requires_receipt_by_default(client, order, qr):
    response = _post_claim(client, order, 1_000_000, app=str(qr.pk), receipt=False)
    assert response.status_code == 400
    assert "receipt" in response.context["claim_form"].errors
    assert not PaymentClaim.objects.exists()


def test_claim_without_receipt_when_setting_off(client, order):
    biz = BusinessSettings.get()
    biz.payment_receipt_required = False
    biz.save()
    response = _post_claim(client, order, 1_000_000, receipt=False)
    assert response.status_code == 302
    claim = PaymentClaim.objects.get()
    assert not claim.receipt and claim.qr is None and claim.method == Payment.Method.CARD_TRANSFER


@pytest.mark.parametrize("amount", ["0", "abc", "", "-"])
def test_claim_invalid_amount(client, order, amount):
    response = _post_claim(client, order, amount)
    assert response.status_code == 400 and "amount" in response.context["claim_form"].errors
    assert not PaymentClaim.objects.exists()


def test_claim_amount_cannot_exceed_balance(client, order):
    response = _post_claim(client, order, order.total + 1)
    assert response.status_code == 400
    assert response.context["claim_form"].non_field_errors()
    assert not PaymentClaim.objects.exists()
    # To'liq summani birdaniga to'lash mumkin (oldindan to'lovdan ko'p bo'lsa ham)
    assert _post_claim(client, order, order.total).status_code == 302


def test_claim_rejects_non_image_receipt(client, order):
    data = {"amount": "1000", "app": "other", "receipt": SimpleUploadedFile("chek.pdf", b"%PDF-1.4", content_type="application/pdf")}
    response = client.post(_claim_url(order), data)
    assert response.status_code == 400 and "receipt" in response.context["claim_form"].errors


def test_claim_receipt_size_limit(client, order, settings):
    settings.UPLOAD_MAX_IMAGE_MB = 0
    response = _post_claim(client, order, 1000)
    assert response.status_code == 400 and "receipt" in response.context["claim_form"].errors


def test_claim_inactive_or_unknown_app_rejected(client, order, qr):
    qr.is_active = False
    qr.save()
    response = _post_claim(client, order, 1000, app=str(qr.pk))
    assert response.status_code == 400 and "app" in response.context["claim_form"].errors


def test_claim_double_submit_creates_one(client, order):
    first = _post_claim(client, order, 1_000_000)
    second = _post_claim(client, order, 1_000_000, follow=True)
    assert first.status_code == 302 and second.status_code == 200
    assert PaymentClaim.objects.count() == 1
    expected = translation.gettext("This payment has already been reported and is waiting for confirmation.")
    assert any(expected == str(m) for m in second.context["messages"])
    # Boshqa summa — alohida xabar
    assert _post_claim(client, order, 500_000).status_code == 302
    assert PaymentClaim.objects.count() == 2


def test_claim_max_pending(client, order):
    for amount in (100_000, 200_000, 300_000):
        assert _post_claim(client, order, amount).status_code == 302
    response = _post_claim(client, order, 400_000)
    assert response.status_code == 400
    assert PaymentClaim.objects.count() == payments.MAX_PENDING_CLAIMS


def test_claim_rate_limit(client, order, monkeypatch):
    from apps.orders import views

    monkeypatch.setattr(views, "CLAIM_RATE_LIMIT", 2)
    assert _post_claim(client, order, "x").status_code == 400  # xato urinish ham hisoblanmaydi
    assert _post_claim(client, order, 100_000).status_code == 302
    assert _post_claim(client, order, 200_000).status_code == 302
    response = _post_claim(client, order, 300_000)
    assert response.status_code == 429
    assert PaymentClaim.objects.count() == 2


def test_claim_when_nothing_due_is_refused(client, order, manager_user):
    order_services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH)
    order_services.confirm_advance(order, manager_user)
    response = _post_claim(client, order, 1000)
    assert response.status_code == 302 and not PaymentClaim.objects.exists()
    assert client.get(_claim_url(order)).status_code == 405


def test_claim_service_guards(order, qr):
    with pytest.raises(ValidationError) as exc:
        payments.create_payment_claim(order, 1000, qr=qr)  # chek yo'q, sozlama yoqilgan
    assert exc.value.error_list[0].code == "receipt"
    with pytest.raises(ValidationError):
        payments.create_payment_claim(order, 0, receipt=make_png())


def test_claims_listed_on_order_page_with_reject_reason(client, order):
    PaymentClaim.objects.create(
        order=order, amount=700_000, status=PaymentClaim.Status.REJECTED, reject_reason="Pul tushmadi"
    )
    html = client.get(order.get_public_url()).content.decode()
    assert "Pul tushmadi" in html and "700\xa0000" in html


def test_cabinet_and_manager_totals_ignore_pending_claims(order):
    PaymentClaim.objects.create(order=order, amount=order.advance_amount)
    order.refresh_from_db()
    assert order.amount_paid == 0
    assert order.balance_due == order.total


def test_cabinet_shows_advance_first_then_balance(client, order, manager_user):
    """Oldindan to'lov kutilayotganda — oldindan to'lov summasi, tasdiqlangach — qolgan qarz."""
    from apps.customers.middleware import SESSION_KEY

    session = client.session
    session[SESSION_KEY] = order.customer_id
    session.save()
    url = reverse("customers:cabinet")
    shown = client.get(url).context["orders"][0]
    assert shown.advance_now == order.advance_amount
    assert format_amount(order.advance_amount) in client.get(url).content.decode()
    order_services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH, manager_user)
    order_services.confirm_advance(order, user=manager_user)
    shown = client.get(url).context["orders"][0]
    assert shown.advance_now == 0 and shown.due_now == order.total - order.advance_amount


# --- Mijozga xabar (tasdiqlash / rad etish) -----------------------------------------------------


def test_customer_notified_on_confirm_and_reject(order, sent, manager_user, django_capture_on_commit_callbacks):
    customer = order.customer
    customer.telegram_id = 999
    customer.save()
    claim = PaymentClaim.objects.create(order=order, amount=1_000_000)
    with django_capture_on_commit_callbacks(execute=True):
        payments.confirm_payment_claim(claim, user=manager_user)
    chat, text, buttons = [c for c in sent["telegram"] if c[0] == 999][0]
    assert order.number in text and "1 000 000" in text.replace("\xa0", " ")
    assert buttons[0][0]["url"].endswith(order.get_public_url())
    sent["telegram"].clear()
    other = PaymentClaim.objects.create(order=order, amount=500_000)
    with django_capture_on_commit_callbacks(execute=True):
        payments.reject_payment_claim(other, "Pul tushmadi", user=manager_user)
    chat, text, _buttons = [c for c in sent["telegram"] if c[0] == 999][0]
    assert "Pul tushmadi" in text and order.number in text


def test_customer_sms_on_reject_when_no_telegram(order, sent, manager_user, django_capture_on_commit_callbacks):
    biz = BusinessSettings.get()
    biz.sms_notifications_enabled = True
    biz.save()
    claim = PaymentClaim.objects.create(order=order, amount=500_000)
    with django_capture_on_commit_callbacks(execute=True):
        payments.reject_payment_claim(claim, "Pul tushmadi", user=manager_user)
    phone, text = sent["sms"][0]
    assert phone == order.customer.phone and order.number in text


# --- Tozalash ---------------------------------------------------------------------------------


def test_purge_deletes_receipts_after_order_closed(order):
    from apps.notifications.tasks import purge_expired_photos

    claim = PaymentClaim.objects.create(order=order, amount=1000)
    claim.receipt.save("chek.png", ContentFile(b"x"), save=True)
    path, storage = claim.receipt.name, claim.receipt.storage
    # Buyurtma ochiq — tegilmaydi
    assert purge_expired_photos() == 0 and storage.exists(path)
    days = BusinessSettings.get().photo_retention_days
    Order.objects.filter(pk=order.pk).update(
        status=Order.Status.CANCELLED, closed_at=timezone.now() - dt.timedelta(days=days - 1)
    )
    assert purge_expired_photos() == 0 and storage.exists(path)
    Order.objects.filter(pk=order.pk).update(closed_at=timezone.now() - dt.timedelta(days=days + 1))
    assert purge_expired_photos() == 1
    claim.refresh_from_db()
    assert not storage.exists(path) and not claim.receipt and claim.receipt_purged_at is not None
    assert purge_expired_photos() == 0  # qayta ishlanmaydi


# --- To'lov haqida sahifa -----------------------------------------------------------------------


def test_payment_info_page_describes_qr(client):
    html = client.get(reverse("pages:payment")).content.decode()
    assert "QR" in html and "Payme" in html
    with translation.override("uz"):
        old = translation.gettext("Online payment (Payme, Click, Uzum) will be available later.")
    assert old not in html
