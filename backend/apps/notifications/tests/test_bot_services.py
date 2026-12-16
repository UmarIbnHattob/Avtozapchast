"""Telegram bot: bot/services.py funksiyalari, handlerlar oqimi (soxta Telegram sessiyasi bilan),
seed_reference va create_manager buyruqlari."""

import datetime as dt
import io
import sys
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

REPO_DIR = Path(__file__).resolve().parents[4]
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from bot import services  # noqa: E402

from apps.customers.models import Customer, TelegramLoginToken  # noqa: E402
from apps.inquiries.models import Inquiry  # noqa: E402
from apps.notifications import services as notify  # noqa: E402

pytestmark = pytest.mark.django_db

TG_ID = 5550001
# 1×1 PNG
PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
    b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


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
    result, customer = services.confirm_login(token.token, TG_ID, TG_ID, "998901112233", "Ali", "ali_tg", "ru")
    assert result == services.LoginResult.OK
    token.refresh_from_db()
    assert token.customer == customer and token.confirmed_at is not None
    assert customer.phone == "+998901112233" and customer.telegram_id == TG_ID and customer.language == "ru"


def test_login_existing_customer_by_phone(customer):
    token = TelegramLoginToken.issue()
    result, found = services.confirm_login(token.token, TG_ID, TG_ID, "+998901234567")
    assert result == services.LoginResult.OK and found == customer
    customer.refresh_from_db()
    assert customer.telegram_id == TG_ID


def test_login_rejects_forwarded_contact():
    token = TelegramLoginToken.issue()
    result, customer = services.confirm_login(token.token, TG_ID, 999, "998901112233")
    assert result == services.LoginResult.MISMATCH and customer is None
    result, _c = services.confirm_login(token.token, TG_ID, None, "998901112233")
    assert result == services.LoginResult.MISMATCH
    token.refresh_from_db()
    assert token.customer is None and token.confirmed_at is None


def test_login_expired_used_missing_bad_phone():
    expired = TelegramLoginToken.issue()
    TelegramLoginToken.objects.filter(pk=expired.pk).update(created_at=timezone.now() - dt.timedelta(minutes=30))
    assert services.confirm_login(expired.token, TG_ID, TG_ID, "998901112233")[0] == services.LoginResult.EXPIRED
    assert services.check_login_token(expired.token) == services.LoginResult.EXPIRED

    used = TelegramLoginToken.issue()
    used.used_at = timezone.now()
    used.save()
    assert services.confirm_login(used.token, TG_ID, TG_ID, "998901112233")[0] == services.LoginResult.USED

    assert services.confirm_login("nope", TG_ID, TG_ID, "998901112233")[0] == services.LoginResult.NOT_FOUND
    fresh = TelegramLoginToken.issue()
    assert services.confirm_login(fresh.token, TG_ID, TG_ID, "12")[0] == services.LoginResult.BAD_PHONE
    assert not Customer.objects.filter(telegram_id=TG_ID).exists()


# --- Havola orqali bog'lash ---------------------------------------------------------------------


def test_link_inquiry_by_token(inquiry):
    info, linked = services.link_by_token("inquiry", inquiry.token, TG_ID, "ali", "ru")
    assert linked and info.number == inquiry.number and info.status == "new"
    assert info.url.endswith(inquiry.get_public_url().lstrip("/")) or inquiry.token in info.url
    inquiry.customer.refresh_from_db()
    assert inquiry.customer.telegram_id == TG_ID and inquiry.customer.telegram_username == "ali"


def test_link_does_not_steal_other_telegram(inquiry):
    customer = inquiry.customer
    customer.telegram_id = 42
    customer.save()
    info, linked = services.link_by_token("inquiry", inquiry.token, TG_ID)
    assert info is not None and not linked
    customer.refresh_from_db()
    assert customer.telegram_id == 42


def test_link_when_telegram_belongs_to_another_customer(inquiry):
    Customer.objects.create(phone="+998909999999", telegram_id=TG_ID)
    info, linked = services.link_by_token("inquiry", inquiry.token, TG_ID)
    assert info is not None and not linked
    inquiry.customer.refresh_from_db()
    assert inquiry.customer.telegram_id is None


def test_link_order_and_invalid_token(quoted_inquiry):
    from apps.orders.models import Order

    order = Order.objects.create(customer=quoted_inquiry.customer, inquiry=quoted_inquiry, goods_total=1000, total=1000)
    info, linked = services.link_by_token("order", order.token, TG_ID)
    assert linked and info.kind == "order" and info.number == order.number
    assert services.link_by_token("order", "bad-token", TG_ID) == (None, False)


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
    data = _request_data(region, phone="+998901234567", phone_verified=False)
    inquiry = services.create_bot_inquiry(TG_ID, "", "uz", data, notify=False)
    assert inquiry.customer == customer
    customer.refresh_from_db()
    assert customer.telegram_id is None
    # Bu Telegram foydalanuvchisi begona mijozning yozuvlarini ko'rmaydi
    assert services.list_customer_records(TG_ID)["inquiries"] == []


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

    def send(text=None, user_id=TG_ID, contact=None, callback=None, reply_to=None, lang="uz"):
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
    out = telegram(f"/start login_{token.token}", lang="ru")
    assert any(getattr(r, "reply_markup", None) is not None for r in out)
    # Boshqa odamning kontakti rad etiladi
    telegram(contact={"phone_number": "998901112233", "first_name": "X", "user_id": 42})
    token.refresh_from_db()
    assert token.confirmed_at is None
    telegram(contact={"phone_number": "998901112233", "first_name": "Vali", "user_id": TG_ID})
    token.refresh_from_db()
    assert token.confirmed_at is not None and token.customer.telegram_id == TG_ID
    assert services.get_language(TG_ID) == "ru"


def test_handler_inquiry_deep_link(telegram, inquiry):
    out = telegram(f"/start inq_{inquiry.token}", lang="en")
    assert inquiry.number in _texts(out)
    inquiry.customer.refresh_from_db()
    assert inquiry.customer.telegram_id == TG_ID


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
    from apps.catalog.models import Category
    from apps.core.models import Holiday
    from apps.vehicles.models import Make, VehicleModel

    out = io.StringIO()
    call_command("seed_reference", stdout=out)
    counts = (Make.objects.count(), VehicleModel.objects.count(), Category.objects.count(), Holiday.objects.count())
    assert counts[0] > 60 and counts[1] > 200 and counts[2] == 15 and counts[3] == 14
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
    assert boss.is_superuser and boss.role == "admin"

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
