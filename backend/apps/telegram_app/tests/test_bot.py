"""Bot: "🛒 Ilovani ochish" (web_app) tugmasi, menyu tugmasi va Mini App'dan kelgan kontakt (kirish tokenisiz)."""

import pytest
from django.utils import timezone

from apps.customers.models import Customer
from apps.notifications.tests.test_bot_services import TG_ID, _texts
from bot import keyboards as kb
from bot import services

pytestmark = pytest.mark.django_db

APP_URL = "https://autozapchast.uz/tg/"


def _web_app_urls(requests):
    urls = []
    for request in requests:
        markup = getattr(request, "reply_markup", None)
        for row in getattr(markup, "inline_keyboard", None) or []:
            for button in row:
                if button.web_app is not None:
                    urls.append(button.web_app.url)
    return urls


def _menu_buttons(requests):
    return [r for r in requests if type(r).__name__ == "SetChatMenuButton"]


def test_web_app_button_when_configured(telegram, settings):
    settings.MINI_APP_URL = APP_URL
    services.set_language(TG_ID, "en")
    out = telegram("/start", lang="en")
    assert "Welcome" in _texts(out)
    assert _web_app_urls(out) == [APP_URL]
    # Asosiy menyu (reply klaviatura) ham yuboriladi
    assert any(type(getattr(r, "reply_markup", None)).__name__ == "ReplyKeyboardMarkup" for r in out)
    # Chat menyusi tugmasi foydalanuvchi tilida Mini App'ni ochadi
    buttons = _menu_buttons(out)
    assert len(buttons) == 1 and buttons[0].chat_id == TG_ID
    assert buttons[0].menu_button.web_app.url == APP_URL and buttons[0].menu_button.text == "Open app"
    # /app buyrug'i
    out = telegram("/app", lang="en")
    assert _web_app_urls(out) == [APP_URL]


def test_language_choice_shows_web_app_button(telegram, settings):
    settings.MINI_APP_URL = APP_URL
    telegram("/start")
    out = telegram(callback="lang:en")
    assert _web_app_urls(out) == [APP_URL]


@pytest.mark.parametrize("url", ["", "http://localhost:8000/tg/", "http://autozapchast.uz/tg/", "https://127.0.0.1/tg/"])
def test_no_web_app_button_without_https(telegram, settings, url):
    settings.MINI_APP_URL = url
    assert kb.web_app_kb() is None and kb.menu_button() is None
    services.set_language(TG_ID, "en")
    out = telegram("/start", lang="en")
    assert "Welcome" in _texts(out)
    assert _web_app_urls(out) == [] and _menu_buttons(out) == []
    out = telegram("/app", lang="en")
    assert _web_app_urls(out) == [] and "Website" in _texts(out)


def test_contact_without_login_token_binds_customer(telegram, settings, customer):
    """Mini App'dagi requestContact: kontakt botga oddiy xabar bo'lib keladi (kirish tokenisiz)."""
    settings.MINI_APP_URL = APP_URL
    services.set_language(TG_ID, "en")
    # Begona (forward qilingan) kontakt bog'lanmaydi
    out = telegram(contact={"phone_number": customer.phone.lstrip("+"), "first_name": "X", "user_id": 42})
    assert "your own phone number" in _texts(out)
    customer.refresh_from_db()
    assert customer.telegram_id is None
    # O'z kontakti — bog'lanadi va tasdiqlanadi
    out = telegram(contact={"phone_number": customer.phone.lstrip("+"), "first_name": "Alisher", "user_id": TG_ID})
    assert "phone number is saved" in _texts(out) and "return to it" in _texts(out)
    customer.refresh_from_db()
    assert customer.telegram_id == TG_ID and customer.telegram_verified_at is not None


def test_contact_during_other_flow_binds_and_keeps_state(telegram, region):
    """Bot so'rov shaklining boshqa qadamida turganda ham Mini App kontakti bog'lanadi (holat saqlanadi)."""
    services.set_language(TG_ID, "en")
    assert "Step 1" in _texts(telegram("📝 Request a part"))
    out = telegram(contact={"phone_number": "998901112244", "first_name": "Vali", "user_id": TG_ID})
    assert "phone number is saved" in _texts(out)
    customer = Customer.objects.get(phone="+998901112244")
    assert customer.telegram_id == TG_ID and customer.telegram_verified_at <= timezone.now()
    # So'rov davom etadi: VIN qadami
    assert "Step 2" in _texts(telegram("JTMHV05J604123456"))


# --- Bot nomi tekshiruvi (saytdagi kirish havolasi to'g'ri botga olib borishi uchun) ---


@pytest.mark.parametrize(
    "configured, actual, ok",
    [("autozapchast_bot", "AutoZapchast_bot", True), ("", "autozapchast_bot", False), ("boshqa_bot", "autozapchast_bot", False)],
)
def test_check_username(settings, configured, actual, ok):
    from bot.main import _check_username

    settings.TELEGRAM_BOT_USERNAME = configured
    assert _check_username(actual) is ok

