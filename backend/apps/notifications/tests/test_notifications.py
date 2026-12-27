import pytest

from apps.core.models import BusinessSettings
from apps.inquiries.models import Inquiry
from apps.inquiries.services import change_inquiry_status, get_or_create_customer, send_quotes
from apps.notifications import services as notify
from apps.orders import services as order_services
from apps.orders.models import Order, Payment
from apps.inquiries.models import Quote

pytestmark = pytest.mark.django_db


@pytest.fixture
def sent(monkeypatch, settings):
    settings.SITE_URL = "https://autozapchast.uz"
    calls = {"telegram": [], "sms": []}
    monkeypatch.setattr(notify, "_enqueue_telegram", lambda chat, text, buttons=None: calls["telegram"].append((chat, text, buttons)))
    monkeypatch.setattr(notify, "_enqueue_sms", lambda phone, text: calls["sms"].append((phone, text)))
    return calls


def test_new_inquiry_notifies_managers_with_buttons(inquiry, manager_user, sent, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        notify.inquiry_created(inquiry)
    chat, text, buttons = sent["telegram"][0]
    assert chat == 111
    assert inquiry.number in text and "JTMHV05J604123456" in text
    callbacks = [b.get("callback_data") for row in buttons for b in row]
    assert f"inq:{inquiry.pk}:in_review" in callbacks


def test_customer_gets_telegram_or_sms(quoted_inquiry, sent, django_capture_on_commit_callbacks):
    customer = quoted_inquiry.customer
    # Telegram ham, SMS ham yo'q → hech narsa yuborilmaydi
    with django_capture_on_commit_callbacks(execute=True):
        notify.inquiry_status_changed(quoted_inquiry)
    assert sent["telegram"] == [] and sent["sms"] == []
    settings = BusinessSettings.get()
    settings.sms_notifications_enabled = True
    settings.save()
    with django_capture_on_commit_callbacks(execute=True):
        notify.inquiry_status_changed(quoted_inquiry)
    assert sent["sms"][0][0] == customer.phone
    assert quoted_inquiry.token in sent["sms"][0][1]
    customer.telegram_id = 555
    customer.language = "ru"
    customer.save()
    with django_capture_on_commit_callbacks(execute=True):
        notify.inquiry_status_changed(quoted_inquiry)
    chat, text, buttons = sent["telegram"][0]
    assert chat == 555
    assert buttons[0][0]["url"] == f"https://autozapchast.uz/ru/sorov/{quoted_inquiry.token}/"


def test_order_flow_sends_messages(quoted_inquiry, manager_user, sent, django_capture_on_commit_callbacks):
    customer = quoted_inquiry.customer
    customer.telegram_id = 777
    customer.save()
    quotes = list(Quote.objects.filter(item__inquiry=quoted_inquiry).order_by("id"))
    with django_capture_on_commit_callbacks(execute=True):
        order = order_services.create_order_from_quotes(quoted_inquiry, [quotes[0], quotes[2]])
    assert any(chat == 777 and order.number in text for chat, text, _ in sent["telegram"])
    assert any(chat == 111 for chat, _, _ in sent["telegram"])
    sent["telegram"].clear()
    # Menejer tasdiqlaydi (100%): mijozga to'lov summasi va sahifa havolasi boradi
    with django_capture_on_commit_callbacks(execute=True):
        order = order_services.confirm_order(order, manager_user, percent=100)
    chat, text, _buttons = sent["telegram"][0]
    assert len(sent["telegram"]) == 1 and chat == 777 and "10\xa0200\xa0000" in text
    sent["telegram"].clear()
    order_services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH)
    with django_capture_on_commit_callbacks(execute=True):
        order_services.confirm_advance(order, manager_user)
    assert len(sent["telegram"]) == 1
    order.refresh_from_db()
    assert order.status == Order.Status.ADVANCE_RECEIVED


def test_needs_info_and_send_quotes_validation(inquiry, manager_user, sent, django_capture_on_commit_callbacks):
    from django.core.exceptions import ValidationError

    with pytest.raises(ValidationError):
        send_quotes(inquiry, manager_user)
    change_inquiry_status(inquiry, Inquiry.Status.NEEDS_INFO, manager_user, message="Texpasport rasmini yuboring")
    inquiry.refresh_from_db()
    assert inquiry.status == Inquiry.Status.NEEDS_INFO
    assert inquiry.manager == manager_user
    with pytest.raises(ValidationError):
        change_inquiry_status(inquiry, Inquiry.Status.ACCEPTED, manager_user)


def test_get_or_create_customer_does_not_overwrite(customer):
    # Tasdiqlanmagan manba (sayt shakli): mavjud mijoz yozuviga umuman tegilmaydi
    same = get_or_create_customer(
        phone=customer.phone, name="Boshqa ism", customer_type="workshop", workshop_name="Usta", language="en",
        consent=True,
    )
    assert same.pk == customer.pk
    same.refresh_from_db()
    assert (same.name, same.customer_type, same.language, same.consent_at) == ("Alisher", "driver", "uz", None)
    # Ishonchli manba (menejer): bo'sh maydonlar to'ldiriladi, mavjud ism saqlanadi
    same = get_or_create_customer(
        phone=customer.phone, name="Boshqa ism", customer_type="workshop", workshop_name="Usta", trusted=True
    )
    assert same.name == "Alisher" and same.customer_type == "workshop" and same.workshop_name == "Usta"
    new = get_or_create_customer(instagram_username="zap_client")
    assert new.phone is None
    assert get_or_create_customer(instagram_username="ZAP_client").pk == new.pk


def test_purge_expired_photos(inquiry, settings):
    import datetime as dt

    from django.core.files.base import ContentFile
    from django.utils import timezone

    from apps.notifications.tasks import purge_expired_photos

    inquiry.registration_photo.save("tex.jpg", ContentFile(b"x"), save=True)
    path = inquiry.registration_photo.name
    storage = inquiry.registration_photo.storage
    assert storage.exists(path)
    inquiry.set_status(Inquiry.Status.NOT_FOUND)
    Inquiry.objects.filter(pk=inquiry.pk).update(closed_at=timezone.now() - dt.timedelta(days=31))
    assert purge_expired_photos() == 1
    inquiry.refresh_from_db()
    assert not storage.exists(path)
    assert inquiry.photos_purged_at is not None


def test_purge_photos_of_stale_open_inquiry(inquiry):
    import datetime as dt

    from django.core.files.base import ContentFile
    from django.utils import timezone

    from apps.core.models import BusinessSettings
    from apps.notifications.tasks import STALE_INQUIRY_MULTIPLIER, purge_expired_photos

    inquiry.registration_photo.save("tex.jpg", ContentFile(b"x"), save=True)
    path = inquiry.registration_photo.name
    storage = inquiry.registration_photo.storage
    days = BusinessSettings.get().photo_retention_days
    # Hali muddati o'tmagan ochiq so'rov — tegilmaydi
    Inquiry.objects.filter(pk=inquiry.pk).update(updated_at=timezone.now() - dt.timedelta(days=days + 1))
    assert purge_expired_photos() == 0 and storage.exists(path)
    # Uzoq vaqt harakatsiz qolgan ochiq so'rov — rasmlar o'chiriladi
    old = timezone.now() - dt.timedelta(days=days * STALE_INQUIRY_MULTIPLIER + 1)
    Inquiry.objects.filter(pk=inquiry.pk).update(updated_at=old)
    assert purge_expired_photos() == 1
    inquiry.refresh_from_db()
    assert not storage.exists(path) and inquiry.photos_purged_at is not None and not inquiry.registration_photo
    assert inquiry.status == Inquiry.Status.NEW


def test_seed_next_year_holidays_task():
    import datetime as dt

    from django.utils import timezone

    from apps.core.models import Holiday
    from apps.notifications.tasks import seed_next_year_holidays

    year = seed_next_year_holidays()
    assert year == timezone.localdate().year + 1
    assert Holiday.objects.filter(date=dt.date(year, 1, 1)).exists()
    assert Holiday.objects.filter(date__year=year).count() == 7


def test_order_created_messages_show_goods_and_shipping(inquiry, manager_user, sent, django_capture_on_commit_callbacks):
    """Buyurtma xabarlarida tovar, chet eldan olib kelish va jami alohida ko'rsatiladi."""
    from django.utils import translation

    from conftest import add_quote

    customer = inquiry.customer
    customer.telegram_id = 777
    customer.language = "en"
    customer.save()
    item = inquiry.items.first()
    quote = add_quote(item, 5_000_000, shipping_price=600_000, shipping_cost=500_000)
    inquiry.set_status(Inquiry.Status.QUOTED)
    with translation.override("en"), django_capture_on_commit_callbacks(execute=True):
        order = order_services.create_order_from_quotes(inquiry, [quote])
    texts = {chat: text for chat, text, _ in sent["telegram"]}
    # Menejer xabari: tovar 10 000 000, olib kelish 600 000, jami 10 600 000, oldindan to'lov faqat tovardan
    assert "10\xa0000\xa0000" in texts[111] and "600\xa0000" in texts[111] and "10\xa0600\xa0000" in texts[111]
    assert "3\xa0000\xa0000" in texts[111]
    # Mijoz xabari ham summa tarkibini ko'rsatadi
    assert order.number in texts[777]
    assert "600\xa0000" in texts[777] and "10\xa0600\xa0000" in texts[777]
    # To'lov summasi mijozga faqat menejer tasdiqlagandan keyin yuboriladi (foiz o'zgarishi mumkin)
    assert "3\xa0000\xa0000" not in texts[777]
    sent["telegram"].clear()
    with translation.override("en"), django_capture_on_commit_callbacks(execute=True):
        order_services.confirm_order(order)
    assert [chat for chat, _, _ in sent["telegram"]] == [777]
    assert "3\xa0000\xa0000" in sent["telegram"][0][1]
