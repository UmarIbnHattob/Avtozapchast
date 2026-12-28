"""Telegram bot: bot/services.py funksiyalari, handlerlar oqimi (soxta Telegram sessiyasi bilan),
seed_reference va create_manager buyruqlari."""

import datetime as dt
import io
import sys
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone, translation

REPO_DIR = Path(__file__).resolve().parents[4]
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from apps.customers.models import Customer, TelegramLoginToken  # noqa: E402
from apps.inquiries.models import Inquiry, ReplyTemplate  # noqa: E402
from apps.notifications import services as notify  # noqa: E402
from bot import services  # noqa: E402

pytestmark = pytest.mark.django_db

TG_ID = 5550001
def _png() -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (2, 2), (200, 30, 30)).save(buffer, format="PNG")
    return buffer.getvalue()


PNG = _png()


@pytest.fixture(autouse=True)
def _english():
    """Matnlar inglizcha msgid bilan tekshiriladi (o'zbekcha tarjimalar qo'shilganda ham testlar buzilmaydi)."""
    from django.utils import translation

    with translation.override("en"):
        yield


@pytest.fixture
def sent(monkeypatch):
    calls = []
    monkeypatch.setattr(notify, "_enqueue_telegram", lambda chat, text, buttons=None: calls.append((chat, text, buttons)))
    monkeypatch.setattr(notify, "_enqueue_sms", lambda phone, text: None)
    return calls


# --- Yordamchilar -----------------------------------------------------------------------------


def test_parse_helpers():
    assert services.parse_number("holat z-2026-123 ?") == "Z-2026-000123"
    assert services.parse_number("B-2026-000045") == "B-2026-000045"
    assert services.parse_number("salom") is None
    items = services.parse_part_lines("Old amortizator x2\n\n• Moy filtri\nKolodka 4 dona")
    assert [(i["name"], i["quantity"]) for i in items] == [("Old amortizator", 2), ("Moy filtri", 1), ("Kolodka", 4)]
    assert services.normalize_language("ru") == "ru"
    assert services.normalize_language("en-US") == "en"
    assert services.normalize_language("de") == "uz"
    assert services.is_button_url("https://autozapchast.uz/sorov/x/")
    assert not services.is_button_url("http://localhost:8000/x/")
    assert not services.is_button_url("http://127.0.0.1:8000/x/")
    assert services.validate_vin("jtmhv05j6 04123456") == "JTMHV05J604123456"
    assert services.validate_vin("salom!") == ""


def test_language_saved_for_unknown_user_and_customer(customer):
    assert services.get_language(TG_ID) is None
    services.set_language(TG_ID, "ru")
    assert services.get_language(TG_ID) == "ru"
    customer.telegram_id = TG_ID
    customer.save()
    services.set_language(TG_ID, "en")
    customer.refresh_from_db()
    assert customer.language == "en"
    assert services.get_language(TG_ID) == "en"


# --- Saytga kirish ------------------------------------------------------------------------------


def test_login_token_confirmed():
    token = TelegramLoginToken.issue()
    assert services.check_login_token(token.token) == services.LoginResult.OK
    outcome = services.confirm_login(token.token, TG_ID, TG_ID, "998901112233", "Ali", "ali_tg", "ru")
    customer = outcome.customer
    assert outcome.result == services.LoginResult.OK and len(outcome.code) == 6 and outcome.code.isdigit()
    token.refresh_from_db()
    assert token.customer == customer and token.confirmed_at is not None and token.code_hash
    assert customer.phone == "+998901112233" and customer.telegram_id == TG_ID and customer.language == "ru"
    assert customer.telegram_verified_at is not None and customer.consent_at is not None
    # Tasdiqlangan token qayta tasdiqlanmaydi (boshqa akkaunt bilan ham)
    assert services.check_login_token(token.token) == services.LoginResult.USED
    again = services.confirm_login(token.token, 777, 777, "998902222222")
    assert again.result == services.LoginResult.USED
    token.refresh_from_db()
    assert token.customer == customer


def test_login_existing_customer_by_phone(customer):
    token = TelegramLoginToken.issue()
    outcome = services.confirm_login(token.token, TG_ID, TG_ID, "+998901234567")
    assert outcome.result == services.LoginResult.OK and outcome.customer == customer
    customer.refresh_from_db()
    assert customer.telegram_id == TG_ID


def test_login_rejects_forwarded_contact():
    token = TelegramLoginToken.issue()
    outcome = services.confirm_login(token.token, TG_ID, 999, "998901112233")
    assert outcome.result == services.LoginResult.MISMATCH and outcome.customer is None
    assert services.confirm_login(token.token, TG_ID, None, "998901112233").result == services.LoginResult.MISMATCH
    token.refresh_from_db()
    assert token.customer is None and token.confirmed_at is None


def test_login_expired_used_missing_bad_phone():
    expired = TelegramLoginToken.issue()
    TelegramLoginToken.objects.filter(pk=expired.pk).update(created_at=timezone.now() - dt.timedelta(minutes=30))
    assert services.confirm_login(expired.token, TG_ID, TG_ID, "998901112233").result == services.LoginResult.EXPIRED
    assert services.check_login_token(expired.token) == services.LoginResult.EXPIRED

    used = TelegramLoginToken.issue()
    used.used_at = timezone.now()
    used.save()
    assert services.confirm_login(used.token, TG_ID, TG_ID, "998901112233").result == services.LoginResult.USED

    assert services.confirm_login("nope", TG_ID, TG_ID, "998901112233").result == services.LoginResult.NOT_FOUND
    fresh = TelegramLoginToken.issue()
    assert services.confirm_login(fresh.token, TG_ID, TG_ID, "12").result == services.LoginResult.BAD_PHONE
    assert not Customer.objects.filter(telegram_id=TG_ID).exists()


# --- Havola orqali bog'lash ---------------------------------------------------------------------


def test_link_inquiry_by_token_subscribes_chat_without_binding(inquiry):
    info, subscribed = services.subscribe_by_token("inquiry", inquiry.token, TG_ID, "ru")
    assert subscribed and info.number == inquiry.number and info.status == "new"
    assert info.url.endswith(inquiry.get_public_url().lstrip("/")) or inquiry.token in info.url
    inquiry.refresh_from_db()
    inquiry.customer.refresh_from_db()
    # Havola Telegramni mijozga BOG'LAMAYDI — faqat shu so'rovga obuna
    assert inquiry.notify_chat_id == TG_ID
    assert inquiry.customer.telegram_id is None and inquiry.customer.language == "uz"
    # Chat shu so'rovni ko'radi, lekin mijozning boshqa yozuvlarini emas
    from apps.inquiries.services import create_inquiry

    other = create_inquiry(inquiry.customer, [{"name": "Secret part"}], channel="site", notify=False)
    records = services.list_customer_records(TG_ID)
    assert [r.number for r in records["inquiries"]] == [inquiry.number]
    assert services.find_own_record(TG_ID, other.number) is None
    assert services.find_own_record(TG_ID, inquiry.number).number == inquiry.number


def test_link_does_not_replace_other_subscriber(inquiry):
    inquiry.notify_chat_id = 42
    inquiry.save()
    info, subscribed = services.subscribe_by_token("inquiry", inquiry.token, TG_ID)
    assert info is not None and not subscribed
    inquiry.refresh_from_db()
    assert inquiry.notify_chat_id == 42


def test_link_for_bound_customer(inquiry):
    customer = inquiry.customer
    customer.telegram_id = TG_ID
    customer.save()
    info, subscribed = services.subscribe_by_token("inquiry", inquiry.token, TG_ID)
    assert subscribed
    inquiry.refresh_from_db()
    assert inquiry.notify_chat_id is None


def test_link_order_and_invalid_token(quoted_inquiry):
    from apps.orders.models import Order

    order = Order.objects.create(customer=quoted_inquiry.customer, inquiry=quoted_inquiry, goods_total=1000, total=1000)
    info, subscribed = services.subscribe_by_token("order", order.token, TG_ID)
    assert subscribed and info.kind == "order" and info.number == order.number
    order.refresh_from_db()
    assert order.notify_chat_id == TG_ID and order.customer.telegram_id is None
    assert services.subscribe_by_token("order", "bad-token", TG_ID) == (None, False)


def test_order_inherits_inquiry_subscription(quoted_inquiry):
    from apps.orders.models import Order

    quoted_inquiry.notify_chat_id = TG_ID
    quoted_inquiry.save()
    order = Order.objects.create(customer=quoted_inquiry.customer, inquiry=quoted_inquiry)
    assert order.notify_chat_id == TG_ID
    assert [r.number for r in services.list_customer_records(TG_ID)["orders"]] == [order.number]


# --- So'rov yaratish -----------------------------------------------------------------------------


def _request_data(region, **extra):
    data = {
        "vin": "jtmhv05j604123456",
        "items": [
            {"name": "Old amortizator", "quantity": 2, "photo": "file-part"},
            {"name": "Moy filtri", "quantity": 1, "photo": ""},
        ],
        "reg_photo": "file-reg",
        "phone": "+998901112233",
        "phone_verified": True,
        "name": "Vali",
        "region_id": region.pk,
    }
    data.update(extra)
    return data


def test_create_inquiry_with_vin_and_photos(region, manager_user, sent, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        inquiry = services.create_bot_inquiry(
            TG_ID, "vali", "ru", _request_data(region), files={"file-part": PNG, "file-reg": PNG}
        )
    assert inquiry.channel == "telegram" and inquiry.vin == "JTMHV05J604123456"
    assert inquiry.region == region and inquiry.language == "ru"
    assert inquiry.contact_method == Inquiry.ContactMethod.TELEGRAM
    assert inquiry.registration_photo.name.startswith("registration/")
    assert inquiry.registration_photo.name.endswith(".png")
    items = list(inquiry.items.all())
    assert [(i.name, i.quantity) for i in items] == [("Old amortizator", 2), ("Moy filtri", 1)]
    assert items[0].photo.name.startswith("items/") and not items[1].photo
    assert items[0].photo.storage.exists(items[0].photo.name)
    customer = inquiry.customer
    assert customer.telegram_id == TG_ID and customer.phone == "+998901112233" and customer.consent_at
    # Menejerga xabar tugmalar bilan, mijozga takroriy xabar yuborilmaydi (bot o'zi javob beradi)
    assert [chat for chat, *_ in sent] == [111]
    assert inquiry.number in sent[0][1]


def test_create_inquiry_without_vin_matches_vehicle(region, make_model):
    make, model = make_model
    vehicle = services.match_vehicle("toyota land cruiser 200 2015 yil")
    assert vehicle["make_id"] == make.pk and vehicle["model_id"] == model.pk and vehicle["year"] == 2015
    data = _request_data(region, vin="", reg_photo="", **vehicle)
    data["items"] = [{"name": "Fara", "quantity": 1, "photo": "missing"}]
    inquiry = services.create_bot_inquiry(TG_ID, "", "uz", data, notify=False)
    assert inquiry.vin == "" and inquiry.make == make and inquiry.model == model and inquiry.year == 2015
    assert inquiry.vehicle_text.startswith("toyota") and not inquiry.registration_photo
    assert inquiry.items.get().photo.name in ("", None)


def test_create_inquiry_validation(region):
    from django.core.exceptions import ValidationError

    with pytest.raises(ValidationError):
        services.create_bot_inquiry(TG_ID, "", "uz", _request_data(region, phone="123"), notify=False)
    with pytest.raises(ValidationError):
        services.create_bot_inquiry(TG_ID, "", "uz", _request_data(region, items=[{"name": " "}]), notify=False)
    assert not Inquiry.objects.exists()


def test_typed_phone_of_other_customer_does_not_link_telegram(customer, region):
    customer.language = "ru"
    customer.name = ""
    customer.save()
    from apps.inquiries.services import create_inquiry

    secret = create_inquiry(customer, [{"name": "Secret part"}], channel="site", notify=False)
    data = _request_data(region, phone="+998901234567", phone_verified=False, name="Attacker Name")
    inquiry = services.create_bot_inquiry(TG_ID, "attacker", "en", data, notify=False)
    assert inquiry.customer == customer and inquiry.notify_chat_id == TG_ID
    customer.refresh_from_db()
    # Mavjud mijoz yozuviga tegilmaydi: Telegram, til, ism, rozilik
    assert customer.telegram_id is None and customer.language == "ru" and customer.name == ""
    assert customer.consent_at is None and customer.telegram_username == ""
    # Begona mijozning boshqa yozuvlari ko'rinmaydi — faqat o'zi yaratgan so'rov
    records = services.list_customer_records(TG_ID)
    assert [r.number for r in records["inquiries"]] == [inquiry.number]
    assert services.find_own_record(TG_ID, secret.number) is None
    # Tokenli havola ham bog'lamaydi
    services.subscribe_by_token("inquiry", inquiry.token, TG_ID, "en")
    customer.refresh_from_db()
    assert customer.telegram_id is None
    assert services.find_own_record(TG_ID, secret.number) is None


def test_typed_new_phone_does_not_create_telegram_customer(region):
    data = _request_data(region, phone="+998935550000", phone_verified=False)
    inquiry = services.create_bot_inquiry(TG_ID, "attacker", "en", data, notify=False)
    customer = inquiry.customer
    assert customer.phone == "+998935550000" and customer.telegram_id is None
    assert not Customer.objects.filter(telegram_id=TG_ID).exists()
    assert services.get_customer(TG_ID) is None


def test_hijack_login_code_not_sent_to_attacker(client, customer, region, settings, monkeypatch):
    """Review #1/#2: qo'lda yozilgan telefon + inq_ havolasi → saytdagi kirish kodi hujumchiga ketmaydi."""
    from django.urls import reverse

    from apps.notifications import tasks

    data = _request_data(region, phone=customer.phone, phone_verified=False)
    inquiry = services.create_bot_inquiry(TG_ID, "", "en", data, notify=False)
    services.subscribe_by_token("inquiry", inquiry.token, TG_ID)
    sent = []
    monkeypatch.setattr(tasks.send_telegram, "delay", lambda chat_id, text: sent.append(chat_id))
    settings.DEBUG = True
    settings.TELEGRAM_BOT_TOKEN = "x"
    response = client.post(reverse("customers:send_code"), {"phone": customer.phone, "consent": "on"})
    assert response.status_code == 302 and sent == []


def test_verified_contact_replaces_stale_telegram(customer):
    """Review #8: telefon egasi tasdiqlangan kontakt bilan kirsa, begona/eskirgan bog'lanish almashtiriladi."""
    customer.telegram_id = 6660002
    customer.save()
    old = Customer.objects.create(phone="+998905550000", telegram_id=TG_ID)
    token = TelegramLoginToken.issue()
    outcome = services.confirm_login(token.token, TG_ID, TG_ID, customer.phone)
    assert outcome.result == services.LoginResult.OK and outcome.customer == customer
    customer.refresh_from_db()
    old.refresh_from_db()
    assert customer.telegram_id == TG_ID and customer.telegram_verified_at is not None
    assert old.telegram_id is None
    assert not Customer.objects.filter(telegram_id=6660002).exists()


def test_save_verified_contact_binds_only_own_contact(customer):
    assert services.save_verified_contact(TG_ID, 999, customer.phone) is None
    customer.refresh_from_db()
    assert customer.telegram_id is None
    assert services.save_verified_contact(TG_ID, TG_ID, customer.phone) == customer
    customer.refresh_from_db()
    assert customer.telegram_id == TG_ID and customer.telegram_verified_at is not None


def test_unverified_site_customer_not_overwritten(customer):
    from apps.inquiries.services import get_or_create_customer

    customer.language = "ru"
    customer.name = ""
    customer.save()
    found = get_or_create_customer(phone=customer.phone, name="X", language="en", consent=True, telegram_id=TG_ID)
    assert found == customer
    customer.refresh_from_db()
    assert (customer.language, customer.name, customer.consent_at, customer.telegram_id) == ("ru", "", None, None)


def test_existing_telegram_customer_is_reused(customer, region):
    customer.telegram_id = TG_ID
    customer.save()
    inquiry = services.create_bot_inquiry(TG_ID, "", "en", _request_data(region, phone="+998907777777"), notify=False)
    assert inquiry.customer == customer
    assert "+998907777777" in inquiry.customer_comment
    assert services.known_contact(TG_ID)["phone"] == "+998901234567"


# --- Mening buyurtmalarim ---------------------------------------------------------------------------


def test_my_orders_listing_and_number_lookup(quoted_inquiry, inquiry):
    from apps.orders.models import Order

    customer = quoted_inquiry.customer
    assert services.list_customer_records(TG_ID)["customer"] is None
    customer.telegram_id = TG_ID
    customer.save()
    order = Order.objects.create(customer=customer, goods_total=5_000_000, total=5_000_000)
    done = Order.objects.create(customer=customer, status=Order.Status.COMPLETED)
    data = services.list_customer_records(TG_ID, "en")
    assert [r.number for r in data["inquiries"]] == [quoted_inquiry.number]
    assert [r.number for r in data["orders"]] == [order.number]
    assert done.number not in [r.number for r in data["orders"]]
    assert data["inquiries"][0].status_display == "Prices sent"

    assert services.find_own_record(TG_ID, order.number.lower()).number == order.number
    assert services.find_own_record(TG_ID, quoted_inquiry.number).kind == "inquiry"
    other = Customer.objects.create(phone="+998905555555")
    foreign = Order.objects.create(customer=other)
    assert services.find_own_record(TG_ID, foreign.number) is None
    assert services.find_own_record(777, order.number) is None


def test_customer_reply_appended(inquiry, manager_user, sent, django_capture_on_commit_callbacks):
    customer = inquiry.customer
    customer.telegram_id = TG_ID
    customer.save()
    replied = f"Request {inquiry.number}: the manager needs more information."
    with django_capture_on_commit_callbacks(execute=True):
        result = services.append_customer_reply(TG_ID, replied, "Dvigatel 2.7, benzin")
    assert result == inquiry
    inquiry.refresh_from_db()
    assert "Dvigatel 2.7, benzin" in inquiry.customer_comment
    assert sent and sent[0][0] == 111 and "Dvigatel 2.7" in sent[0][1]
    assert services.append_customer_reply(999, replied, "x") is None


# --- Menejer tugmalari ------------------------------------------------------------------------------


def test_manager_action_permission(inquiry, customer):
    result = services.manager_action(999, inquiry.pk, "in_review")
    assert not result.ok and result.message == "Access denied."
    assert services.manager_can_act(999, inquiry.pk)[0] is False
    inquiry.refresh_from_db()
    assert inquiry.status == Inquiry.Status.NEW


def test_manager_action_inactive_or_non_staff(inquiry, django_user_model):
    django_user_model.objects.create_user(username="x", password="Parol-12345", telegram_id=222, is_staff=False)
    django_user_model.objects.create_user(username="y", password="Parol-12345", telegram_id=333, is_staff=True,
                                          is_active=False)
    assert not services.manager_action(222, inquiry.pk, "in_review").ok
    assert not services.manager_action(333, inquiry.pk, "in_review").ok


def test_manager_in_review(inquiry, manager_user):
    result = services.manager_action(111, inquiry.pk, "in_review")
    assert result.ok and inquiry.number in result.message
    inquiry.refresh_from_db()
    assert inquiry.status == Inquiry.Status.IN_REVIEW and inquiry.manager == manager_user


def test_manager_quoted_without_quotes(inquiry, manager_user):
    result = services.manager_action(111, inquiry.pk, "quoted")
    assert not result.ok and result.message == "Add price options in the panel first."
    inquiry.refresh_from_db()
    assert inquiry.status == Inquiry.Status.NEW


def test_manager_quoted_with_quotes(quoted_inquiry, manager_user, sent, django_capture_on_commit_callbacks):
    quoted_inquiry.set_status(Inquiry.Status.IN_REVIEW)
    with django_capture_on_commit_callbacks(execute=True):
        result = services.manager_action(111, quoted_inquiry.pk, "quoted")
    assert result.ok
    quoted_inquiry.refresh_from_db()
    assert quoted_inquiry.status == Inquiry.Status.QUOTED


def test_manager_needs_info_and_not_found(inquiry, manager_user, sent, django_capture_on_commit_callbacks):
    assert not services.manager_action(111, inquiry.pk, "needs_info", "  ").ok
    customer = inquiry.customer
    customer.telegram_id = TG_ID
    customer.save()
    with django_capture_on_commit_callbacks(execute=True):
        result = services.manager_action(111, inquiry.pk, "needs_info", "Dvigatel hajmi qancha?")
    assert result.ok
    inquiry.refresh_from_db()
    assert inquiry.status == Inquiry.Status.NEEDS_INFO
    assert inquiry.clarification_message == "Dvigatel hajmi qancha?"
    assert any(chat == TG_ID and "Dvigatel hajmi" in text for chat, text, _b in sent)
    assert services.manager_action(111, inquiry.pk, "not_found").ok
    assert not services.manager_action(111, inquiry.pk, "accepted").ok
    assert not services.manager_action(111, 999999, "in_review").ok


def test_manager_lists_and_card(inquiry, manager_user):
    assert [i.pk for i in services.latest_open_inquiries()] == [inquiry.pk]
    lines = services.manager_inquiry_lines(services.latest_open_inquiries())
    assert inquiry.number in lines[0][1]
    text, buttons = services.inquiry_card(inquiry.pk)
    assert inquiry.number in text
    assert services.inquiry_card(999999) is None
    assert services.open_counts()["new"] == 1


# --- Handlerlar: soxta Telegram sessiyasi bilan to'liq oqim ------------------------------------------------


class FakeSession:
    """Telegram'ga yuborilgan so'rovlarni yozib oladi."""

    def __init__(self):
        from aiogram.client.session.base import BaseSession

        class _Session(BaseSession):
            async def make_request(inner, bot, method, timeout=None):  # noqa: N805
                self.requests.append(method)
                return True

            async def stream_content(inner, *args, **kwargs):  # noqa: N805
                yield b""

            async def close(inner):  # noqa: N805
                pass

        self.requests = []
        self.session = _Session()

    def texts(self):
        return [getattr(m, "text", None) for m in self.requests if getattr(m, "text", None)]


_DISPATCHER = None


@pytest.fixture
def telegram():
    from aiogram import Bot
    from aiogram.client.default import DefaultBotProperties
    from aiogram.fsm.storage.memory import MemoryStorage

    from bot.main import build_dispatcher

    fake = FakeSession()
    bot = Bot("123456:TEST", session=fake.session, default=DefaultBotProperties(parse_mode="HTML"))
    # Routerlar modul darajasida — dispatcher bir marta quriladi, FSM xotirasi har testda tozalanadi
    global _DISPATCHER
    if _DISPATCHER is None:
        _DISPATCHER = build_dispatcher(MemoryStorage())
    dp = _DISPATCHER
    dp.fsm.storage.storage.clear()
    counter = {"update": 0, "message": 0}

    def send(text=None, user_id=TG_ID, contact=None, callback=None, reply_to=None, lang="uz", concurrent=1,
             photo=None):
        from aiogram.types import Update
        from asgiref.sync import async_to_sync

        counter["update"] += 1
        counter["message"] += 1
        user = {"id": user_id, "is_bot": False, "first_name": "Vali", "language_code": lang}
        chat = {"id": user_id, "type": "private"}
        message = {"message_id": counter["message"], "date": 0, "chat": chat, "from": user}
        if text is not None:
            message["text"] = text
            if text.startswith("/"):
                message["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
        if contact is not None:
            message["contact"] = contact
        if photo is not None:
            message["photo"] = [{"file_id": photo, "file_unique_id": "u", "width": 90, "height": 90}]
        if reply_to is not None:
            message["reply_to_message"] = {
                "message_id": 1, "date": 0, "chat": chat, "text": reply_to,
                "from": {"id": 1, "is_bot": True, "first_name": "Bot"},
            }
        payload = {"update_id": counter["update"]}
        if callback is not None:
            payload["callback_query"] = {
                "id": str(counter["update"]), "from": user, "chat_instance": "x", "data": callback,
                "message": {"message_id": 1, "date": 0, "chat": chat, "text": "card",
                            "from": {"id": 1, "is_bot": True, "first_name": "Bot"}},
            }
        else:
            payload["message"] = message
        before = len(fake.requests)
        update = Update.model_validate(payload, context={"bot": bot})
        if concurrent > 1:
            import asyncio

            async def feed_all():
                updates = [update] + [
                    update.model_copy(update={"update_id": update.update_id + 1000 + i}) for i in range(concurrent - 1)
                ]
                await asyncio.gather(*(dp.feed_update(bot, u) for u in updates))

            async_to_sync(feed_all)()
        else:
            async_to_sync(dp.feed_update)(bot, update)
        return fake.requests[before:]

    return send


def _texts(requests):
    return " | ".join(str(getattr(r, "text", "") or "") for r in requests)


def test_handler_start_asks_language_then_menu(telegram):
    out = telegram("/start")
    assert "Choose a language" in _texts(out)
    out = telegram(callback="lang:en")
    assert "Welcome" in _texts(out)
    assert services.get_language(TG_ID) == "en"


def test_handler_full_request_flow(telegram, region, manager_user, sent, django_capture_on_commit_callbacks):
    services.set_language(TG_ID, "en")
    assert "Step 1" in _texts(telegram("📝 Request a part"))
    assert "does not look like a VIN" in _texts(telegram("!!"))
    assert "Step 2" in _texts(telegram("JTMHV05J604123456"))
    assert "Parts in the request: 2" in _texts(telegram("Old amortizator x2\nMoy filtri"))
    assert "Step 3" in _texts(telegram("✅ Done"))
    assert "Step 4" in _texts(telegram(contact={"phone_number": "998901112233", "first_name": "Vali",
                                                "user_id": TG_ID}))
    out = telegram(callback=f"reg:{region.pk}")
    assert "Check your request" in _texts(out) and "privacy" in _texts(out)
    with django_capture_on_commit_callbacks(execute=True):
        out = telegram(callback="req:confirm")
    inquiry = Inquiry.objects.get()
    assert inquiry.number in _texts(out)
    assert inquiry.items.count() == 2 and inquiry.customer.telegram_id == TG_ID
    assert inquiry.region == region and inquiry.vin == "JTMHV05J604123456"
    # Qayta bosish yangi so'rov yaratmaydi
    telegram(callback="req:confirm")
    assert Inquiry.objects.count() == 1
    # Mening buyurtmalarim
    assert inquiry.number in _texts(telegram("📦 My orders"))
    assert inquiry.number in _texts(telegram(inquiry.number))


def test_handler_login_deep_link(telegram):
    token = TelegramLoginToken.issue()
    out = telegram(f"/start login_{token.token}", lang="en")
    assert any(getattr(r, "reply_markup", None) is not None for r in out)
    # Fishingdan ogohlantirish: domen va "o'zingiz ochmagan bo'lsangiz" matni, rozilik
    assert "autozapchast.uz" in _texts(out) and "do not share your number" in _texts(out)
    assert "privacy" in _texts(out)
    # Boshqa odamning kontakti rad etiladi
    telegram(contact={"phone_number": "998901112233", "first_name": "X", "user_id": 42})
    token.refresh_from_db()
    assert token.confirmed_at is None
    out = telegram(contact={"phone_number": "998901112233", "first_name": "Vali", "user_id": TG_ID}, lang="en")
    token.refresh_from_db()
    assert token.confirmed_at is not None and token.customer.telegram_id == TG_ID
    assert "login code" in _texts(out) and "<code>" in _texts(out)
    assert services.get_language(TG_ID) == "en"


def test_handler_inquiry_deep_link(telegram, inquiry):
    out = telegram(f"/start inq_{inquiry.token}", lang="en")
    assert inquiry.number in _texts(out)
    inquiry.customer.refresh_from_db()
    inquiry.refresh_from_db()
    assert inquiry.customer.telegram_id is None and inquiry.notify_chat_id == TG_ID


def test_handler_manager_buttons(telegram, inquiry, manager_user, sent):
    from aiogram.methods import AnswerCallbackQuery

    out = telegram(callback=f"inq:{inquiry.pk}:in_review", user_id=777)
    answers = [r for r in out if isinstance(r, AnswerCallbackQuery)]
    assert answers and answers[0].show_alert
    inquiry.refresh_from_db()
    assert inquiry.status == Inquiry.Status.NEW

    telegram(callback=f"inq:{inquiry.pk}:in_review", user_id=111)
    inquiry.refresh_from_db()
    assert inquiry.status == Inquiry.Status.IN_REVIEW

    out = telegram(callback=f"inq:{inquiry.pk}:quoted", user_id=111)
    answers = [r for r in out if isinstance(r, AnswerCallbackQuery)]
    assert answers[0].show_alert

    telegram(callback=f"inq:{inquiry.pk}:needs_info", user_id=111)
    telegram("Dvigatel hajmini yozing", user_id=111)
    inquiry.refresh_from_db()
    assert inquiry.status == Inquiry.Status.NEEDS_INFO and inquiry.clarification_message == "Dvigatel hajmini yozing"

    out = telegram("/new", user_id=111)
    assert inquiry.number in str([getattr(r, "reply_markup", None) for r in out])
    assert "/manager/" in _texts(telegram("/panel", user_id=111))  # localhost — havola matnda
    assert "/manager/" not in _texts(telegram("/panel", user_id=777))


def test_handler_customer_reply_and_fallback(telegram, inquiry, manager_user, sent):
    customer = inquiry.customer
    customer.telegram_id = TG_ID
    customer.save()
    services.set_language(TG_ID, "en")
    assert "did not understand" in _texts(telegram("just text"))
    telegram("Javobim: 2.7 benzin", reply_to=f"{inquiry.number}: more info needed")
    inquiry.refresh_from_db()
    assert "2.7 benzin" in inquiry.customer_comment


# --- Boshqaruv buyruqlari -------------------------------------------------------------------------------


def test_seed_reference_idempotent():
    from apps.catalog.category_tree import iter_nodes
    from apps.catalog.models import Category
    from apps.core.models import Holiday
    from apps.vehicles.models import Make, VehicleModel

    out = io.StringIO()
    call_command("seed_reference", stdout=out)
    counts = (Make.objects.count(), VehicleModel.objects.count(), Category.objects.count(), Holiday.objects.count())
    assert counts[0] > 60 and counts[1] > 200 and counts[2] == len(list(iter_nodes())) and counts[3] == 14
    assert "Ramazon" in out.getvalue()
    call_command("seed_reference", stdout=io.StringIO())
    assert counts == (Make.objects.count(), VehicleModel.objects.count(), Category.objects.count(),
                      Holiday.objects.count())
    year = timezone.localdate().year
    holiday = Holiday.objects.get(date=dt.date(year, 3, 21))
    assert holiday.name_ru == "Праздник Навруз" and holiday.name_uz_cyrl == "Наврўз байрами"
    toyota = Make.objects.get(name="Toyota")
    assert {t.code for t in toyota.vehicle_types.all()} == {"car", "bus"}
    assert Make.objects.get(name="Volvo").models.get(name="FH").vehicle_type.code == "truck"
    category = Category.objects.get(slug="brakes")
    assert (category.name_uz, category.name_ru, category.name_en) == ("Tormoz tizimi", "Тормозная система", "Brakes")


def test_seed_reference_keeps_admin_edits():
    from apps.catalog.models import Category

    call_command("seed_reference", "--only", "categories", stdout=io.StringIO())
    Category.objects.filter(slug="engine").update(name_uz="Motor")
    call_command("seed_reference", "--only", "categories", "--only", "holidays", "--year", "2030",
                 stdout=io.StringIO())
    assert Category.objects.get(slug="engine").name_uz == "Motor"


def test_create_manager_command(django_user_model):
    call_command("create_manager", "ali", "Kuchli-Parol-2026", "--telegram-id", "123", stdout=io.StringIO())
    user = django_user_model.objects.get(username="ali")
    assert user.check_password("Kuchli-Parol-2026") and user.telegram_id == 123
    assert user.is_staff and user.is_active and user.role == "manager" and not user.is_superuser
    assert services.get_manager(123) == user

    call_command("create_manager", "boss", "Kuchli-Parol-2026", "--admin", stdout=io.StringIO())
    boss = django_user_model.objects.get(username="boss")
    # Admin superuser emas — huquqlari "Admins" guruhidan
    assert not boss.is_superuser and boss.is_staff and boss.role == "admin"
    assert boss.groups.filter(name="Admins").exists()

    with pytest.raises(CommandError):
        call_command("create_manager", "boss", "Kuchli-Parol-2026", "--telegram-id", "123", stdout=io.StringIO())
    with pytest.raises(CommandError):
        call_command("create_manager", "weak", "123", stdout=io.StringIO())
    # Mavjud hisob: parolsiz faqat Telegram ID yangilanadi
    call_command("create_manager", "ali", "--telegram-id", "456", "--no-input", stdout=io.StringIO())
    user.refresh_from_db()
    assert user.telegram_id == 456 and user.check_password("Kuchli-Parol-2026")


def test_handler_plain_vin_starts_request(telegram):
    services.set_language(TG_ID, "en")
    out = telegram("JTMHV05J604123456")
    assert "Step 2" in _texts(out) and "JTMHV05J604123456" in _texts(out)
    assert "Parts in the request: 1" in _texts(telegram("Fara chap"))


def test_handler_manager_show_card(telegram, inquiry, manager_user):
    out = telegram(callback=f"inq:{inquiry.pk}:show", user_id=111)
    assert inquiry.number in _texts(out)
    markup = [getattr(r, "reply_markup", None) for r in out if getattr(r, "text", None)]
    assert f"inq:{inquiry.pk}:in_review" in str(markup)


# --- QA tuzatishlari: FSM buyruqlari, uzun matn, takroriy tasdiqlash, viloyat, rasm --------------------------


def _start_request_until_parts(telegram):
    services.set_language(TG_ID, "en")
    telegram("📝 Request a part")
    telegram("JTMHV05J604123456")


def test_handler_commands_inside_fsm_are_not_data(telegram, inquiry):
    _start_request_until_parts(telegram)
    telegram("Fara chap")
    out = telegram("/orders")
    assert "Parts in the request" not in _texts(out)
    out = telegram("📦 My orders")
    assert "Parts in the request" not in _texts(out)
    # So'rov davom etadi va menyu tugmasi qism sifatida qo'shilmagan
    assert "Parts in the request: 2" in _texts(telegram("Moy filtri"))
    # VIN bosqichida ham buyruq "VIN emas" deb qabul qilinmaydi
    telegram("📝 Request a part")
    assert "does not look like a VIN" not in _texts(telegram("/orders"))


def test_handler_long_summary_fits_telegram_limit(telegram, region):
    from apps.notifications.telegram import MESSAGE_LIMIT, tg_len

    _start_request_until_parts(telegram)
    long_name = "Juda uzun qism nomi & <b>teg</b> " * 10
    for index in range(services.MAX_ITEMS):
        telegram(f"{index} {long_name}"[: services.MAX_TEXT])
    telegram("✅ Done")
    telegram(contact={"phone_number": "998901112233", "first_name": "Vali", "user_id": TG_ID})
    out = telegram(callback=f"reg:{region.pk}")
    summary = [r.text for r in out if getattr(r, "text", None) and "Check your request" in r.text][0]
    assert tg_len(summary) <= MESSAGE_LIMIT and "privacy" in summary
    assert "&lt;b&gt;" in summary and "<b>teg" not in summary


def test_handler_invalid_region_rejected(telegram, region):
    _start_request_until_parts(telegram)
    telegram("Fara")
    telegram("✅ Done")
    telegram(contact={"phone_number": "998901112233", "first_name": "Vali", "user_id": TG_ID})
    out = telegram(callback="reg:999999")
    assert "Check your request" not in _texts(out) and "Choose the region" in _texts(out)
    from django.core.exceptions import ValidationError

    with pytest.raises(ValidationError):
        services.create_bot_inquiry(TG_ID, "", "en", _request_data(region, region_id=999999), notify=False)
    assert not Inquiry.objects.exists()


def test_submit_key_prevents_duplicates(region):
    data = _request_data(region, submit_key="abc123")
    services.create_bot_inquiry(TG_ID, "", "en", data, notify=False)
    with pytest.raises(services.DuplicateSubmission):
        services.create_bot_inquiry(TG_ID, "", "en", data, notify=False)
    assert Inquiry.objects.count() == 1


def test_double_tap_confirm_creates_one_inquiry(telegram, region, manager_user, sent):
    """Review #6: "Tasdiqlash" bir vaqtda ikki marta bosilsa ham bitta so'rov yaratiladi."""
    _start_request_until_parts(telegram)
    telegram("Fara")
    telegram("✅ Done")
    telegram(contact={"phone_number": "998901112233", "first_name": "Vali", "user_id": TG_ID})
    telegram(callback=f"reg:{region.pk}")
    telegram(callback="req:confirm", concurrent=2)
    assert Inquiry.objects.count() == 1


def test_bad_photos_are_rejected_and_counted(region):
    files = {"file-part": b"not an image at all", "file-reg": PNG}
    inquiry = services.create_bot_inquiry(TG_ID, "", "en", _request_data(region), files=files, notify=False)
    assert inquiry.skipped_photos == 1
    assert not inquiry.items.first().photo and inquiry.registration_photo.name.endswith(".png")
    assert "Photos not received from Telegram: 1" in inquiry.customer_comment


def _in_any_language(msgid, text, **params):
    """Matn istalgan interfeys tilida (en, uz, uz-cyrl, ru) chiqqanini tekshiradi."""
    for lang in ("en", "uz", "uz-cyrl", "ru"):
        with translation.override(lang):
            translated = translation.gettext(msgid)
        if (translated % params if params else translated) in text:
            return True
    return False


def test_manager_needs_info_reports_real_channel(telegram, inquiry, manager_user, sent):
    telegram(callback=f"inq:{inquiry.pk}:needs_info", user_id=111)
    out = telegram("Dvigatel hajmini yozing", user_id=111)
    # Mijozda Telegram yo'q, SMS o'chiq — "yuborildi" deyilmaydi, telefon ko'rsatiladi
    # Menejer tili qaysi bo'lishidan qat'i nazar: "yetkazilmadi" xabari (istalgan tilda) va telefon
    not_delivered = "The customer has no Telegram and SMS is off — the message was NOT delivered. Please call: %(phone)s"
    assert _in_any_language(not_delivered, _texts(out), phone=inquiry.customer.phone), _texts(out)
    inquiry.notify_chat_id = TG_ID
    inquiry.save()
    telegram(callback=f"inq:{inquiry.pk}:needs_info", user_id=111)
    out = telegram("Yana savol", user_id=111)
    assert _in_any_language("The message has been sent to the customer in Telegram.", _texts(out)), _texts(out)
    result = services.manager_action(111, inquiry.pk, "needs_info", "x" * (services.MAX_CLARIFICATION + 1))
    assert not result.ok


def test_notify_customer_sends_to_subscribed_chat_and_dedupes(inquiry, sent):
    customer = inquiry.customer
    assert notify.notify_customer(customer, lambda: "hi") is None
    assert notify.notify_customer(customer, lambda: "hi", extra_chat_id=TG_ID) == "telegram"
    customer.telegram_id = TG_ID
    customer.save()
    assert notify.notify_customer(customer, lambda: "hi", extra_chat_id=TG_ID) == "telegram"
    customer.telegram_id = 42
    customer.save()
    notify.notify_customer(customer, lambda: "hi", extra_chat_id=TG_ID)
    assert [chat for chat, *_ in sent] == [TG_ID, TG_ID, 42, TG_ID]


def test_status_notification_goes_to_subscribed_chat(inquiry, manager_user, sent, django_capture_on_commit_callbacks):
    services.subscribe_by_token("inquiry", inquiry.token, TG_ID)
    with django_capture_on_commit_callbacks(execute=True):
        services.manager_action(111, inquiry.pk, "not_found")
    assert any(chat == TG_ID for chat, *_ in sent)


def test_long_manager_notification_is_truncated(inquiry):
    from apps.notifications.telegram import MESSAGE_LIMIT, tg_len

    for index in range(20):
        inquiry.items.create(name=(f"{index} " + "Uzun nom & <i> " * 30)[:255], quantity=1)
    inquiry.customer_comment = "Izoh <b>" * 500
    inquiry.save()
    text = notify._inquiry_manager_text(inquiry, "🆕 New request")
    assert tg_len(text) <= MESSAGE_LIMIT and text.count("<b>") == text.count("</b>")


def test_create_manager_validation(django_user_model, monkeypatch):
    with pytest.raises(CommandError):
        call_command("create_manager", "a b", "Kuchli-Parol-2026", stdout=io.StringIO())
    for bad in ("0", "-5"):
        with pytest.raises(CommandError):
            call_command("create_manager", "ali", "Kuchli-Parol-2026", "--telegram-id", bad, stdout=io.StringIO())
    assert not django_user_model.objects.exists()

    def eof(prompt=""):
        raise EOFError

    monkeypatch.setattr("getpass.getpass", eof)
    with pytest.raises(CommandError):
        call_command("create_manager", "vali", stdout=io.StringIO())
    monkeypatch.setattr("getpass.getpass", lambda prompt="": "")
    with pytest.raises(CommandError):
        call_command("create_manager", "vali", stdout=io.StringIO(), stderr=io.StringIO())


def test_seed_reference_year_validation_and_spelling():
    from apps.catalog.models import Category
    from apps.vehicles.models import VehicleType

    for bad in ("0", "10000"):
        with pytest.raises(CommandError):
            call_command("seed_reference", "--only", "holidays", "--year", bad, stdout=io.StringIO())
    call_command("seed_reference", "--only", "categories", stdout=io.StringIO())
    Category.objects.filter(slug="engine").update(name_uz_cyrl="Двигател")
    VehicleType.objects.filter(code="car").update(name_uz_cyrl="Енгил автомобил")
    call_command("seed_reference", "--only", "categories", stdout=io.StringIO())
    assert Category.objects.get(slug="engine").name_uz_cyrl == "Двигатель"
    assert Category.objects.get(slug="steering").name_uz_cyrl == "Руль бошқаруви"
    assert VehicleType.objects.get(code="car").name_uz_cyrl == "Енгил автомобиль"


def test_seed_pages_privacy_has_retention_from_settings():
    from apps.core.models import BusinessSettings
    from apps.pages.models import Page

    settings_obj = BusinessSettings.get()
    settings_obj.photo_retention_days = 45
    settings_obj.save()
    call_command("seed_pages", "--force", stdout=io.StringIO())
    page = Page.objects.get(slug="privacy")
    assert "45" in page.body_en and "135" in page.body_en and "Instagram" in page.body_en
    assert "{photo_days}" not in page.body_ru and "Telegram" in page.body_uz_cyrl


def test_order_info_shows_goods_and_shipping(quoted_inquiry):
    from apps.orders.models import Order

    order = Order.objects.create(customer=quoted_inquiry.customer, inquiry=quoted_inquiry, goods_total=1_000_000,
                                 shipping_total=200_000, total=1_200_000)
    info, _subscribed = services.subscribe_by_token("order", order.token, TG_ID, "en")
    assert any("1\xa0200\xa0000" in line for line in info.extra)
    assert any("1\xa0000\xa0000" in line and "200\xa0000" in line for line in info.extra)
    # Olib kelish narxi bo'lmasa — qo'shimcha qator yo'q
    order.shipping_total = 0
    order.save(update_fields=["shipping_total"])
    info, _subscribed = services.subscribe_by_token("order", order.token, TG_ID, "en")
    assert len(info.extra) == 1


# --- Tayyor savollar va mijoz javobi -------------------------------------------------------------------


@pytest.fixture
def asked(inquiry):
    """Mijozdan aniqlik so'ralgan so'rov (mijoz botga ulangan)."""
    inquiry.customer.telegram_id = TG_ID
    inquiry.customer.save()
    inquiry.status = Inquiry.Status.NEEDS_INFO
    inquiry.vin = ""
    inquiry.save()
    services.set_language(TG_ID, "ru")
    inquiry.customer.refresh_from_db()
    return inquiry


def test_ready_question_is_sent_in_customer_language(telegram, asked, manager_user, sent,
                                                     django_capture_on_commit_callbacks):
    asked.status = Inquiry.Status.NEW
    asked.save()
    template = ReplyTemplate.objects.order_by("sort_order").first()
    out = telegram(callback=f"inq:{asked.pk}:needs_info", user_id=111)
    data = [b.callback_data for r in out for row in getattr(getattr(r, "reply_markup", None), "inline_keyboard", None)
            or [] for b in row]
    assert f"rtpl:{asked.pk}:{template.pk}" in data
    with django_capture_on_commit_callbacks(execute=True):
        telegram(callback=f"rtpl:{asked.pk}:{template.pk}", user_id=111)
    asked.refresh_from_db()
    assert asked.status == Inquiry.Status.NEEDS_INFO and asked.clarification_message == template.text_ru
    # Holat tozalangan: keyingi matn mijozga ketib qolmaydi
    telegram("oddiy matn", user_id=111)
    asked.refresh_from_db()
    assert asked.clarification_message == template.text_ru


def test_ready_question_only_for_staff(telegram, asked):
    template = ReplyTemplate.objects.first()
    telegram(callback=f"rtpl:{asked.pk}:{template.pk}", user_id=777)
    asked.refresh_from_db()
    assert asked.clarification_message == ""


def test_plain_vin_answers_the_question_instead_of_new_request(telegram, asked, manager_user, sent):
    out = telegram("JTMHV05J604123456")
    asked.refresh_from_db()
    assert asked.number in _texts(out)
    assert asked.vin == "JTMHV05J604123456" and "JTMHV05J604123456" in asked.customer_comment


def test_photo_answer_is_forwarded_to_managers(telegram, asked, manager_user, sent, monkeypatch,
                                               django_capture_on_commit_callbacks):
    from apps.notifications import tasks

    photos = []
    monkeypatch.setattr(tasks.send_telegram_photo, "delay", lambda *args: photos.append(args))
    with django_capture_on_commit_callbacks(execute=True):
        out = telegram(photo="FILE1")
    asked.refresh_from_db()
    assert asked.number in _texts(out) and asked.customer_comment
    assert photos and photos[0][:2] == (111, "FILE1") and asked.number in photos[0][2]


def test_answer_is_not_guessed_between_two_requests(telegram, asked, inquiry):
    Inquiry.objects.create(customer=asked.customer, status=Inquiry.Status.NEEDS_INFO)
    assert services.append_customer_reply(TG_ID, "", "chap tomon") is None
    # Raqamli xabarga javob berilsa — aniq
    assert services.append_customer_reply(TG_ID, f"Request {asked.number}", "chap tomon") == asked


def test_photo_without_question_gets_a_hint(telegram):
    services.set_language(TG_ID, "en")
    assert _texts(telegram(photo="FILE1"))
