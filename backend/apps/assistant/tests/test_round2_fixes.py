"""QA 2-tur: shaxsiy ma'lumot tozalash (ism so'zlari, telefon formatlari, oxirgi himoya, "Katalogdan topish")
va qoidalar parseri (lotin yozuvidagi ruscha muddat, "120$ / 90$ аналог")."""

import json

import pytest
from django.urls import reverse

from apps.assistant import providers, services
from apps.assistant.models import AIUsage
from apps.assistant.parser import build_brand_index, parse_supplier_message
from apps.assistant.scrub import find_personal_data, scrub_personal_data

from .test_ai import GOOD_ITEMS, HARD_TEXT, Recorder, ai_on, chat_payload  # noqa: F401 — fixture

pytestmark = pytest.mark.django_db

KNOWN = ["Alisher Karimov", "+998901234567", "JTMHV05J604123456"]


# --- 6. Tozalash ---------------------------------------------------------------------------------


@pytest.mark.parametrize("text, secret", [
    ("Alisher aka uchun 48510-60320", "Alisher"),
    ("Alisherga ayting, 85$", "Alisher"),
    ("Karimov buyurtmasi", "Karimov"),
    ("Для Алишера, 85$", "Алишер"),
    ("Каримов просил", "Каримов"),
    ("ALISHER KARIMOV", "ALISHER"),
])
def test_known_name_words_removed_in_any_script(text, secret):
    cleaned, found = scrub_personal_data(text, KNOWN)
    assert secret not in cleaned
    assert "name" in found


@pytest.mark.parametrize("text", [
    "+998 90 123 45 67", "+998901234567", "998901234567", "998 90 123-45-67", "8 90 123 45 67", "8901234567",
    "901234567", "(90)1234567", "90 123 45 67", "90-123-45-67", "(90) 123-45-67",
])
def test_known_phone_removed_in_all_formats(text):
    cleaned, found = scrub_personal_data(f"zvonite {text} pozhaluysta", KNOWN)
    assert "123" not in cleaned and "4567" not in cleaned, cleaned
    assert "phone" in found


@pytest.mark.parametrize("text, secret", [
    ("zvonite 89991234567", "89991234567"),
    ("8 (999) 123-45-67 Москва", "123-45-67"),
    ("89991234567 Иван", "89991234567"),
    ("7 999 123 45 67", "123 45 67"),
    ("0501234567 Dubai", "0501234567"),
    ("050 123 4567", "123 4567"),
    ("971501234567", "971501234567"),
    ("971 50 123 4567", "123 4567"),
    ("(90)1234567", "1234567"),
    ("90 123 45 67", "123 45 67"),
    ("viber 380501234567", "380501234567"),
    ("звоните 0 371 2345678", "2345678"),
    ("telefon raqamim 912345678", "912345678"),
])
def test_phone_formats_without_known_values(text, secret):
    cleaned, found = scrub_personal_data(text)
    assert secret not in cleaned, cleaned
    assert "phone" in found


@pytest.mark.parametrize("text", [
    "Toyota 04465-60320 45$",
    "Toyota 0446560320 45$",
    "Toyota 90915-YZZD4 8$",
    "Toyota 9091510003 8$",
    "Toyota 89661-60K20 900$",
    "Bosch 0986494123 45$",
    "Bosch 0 986 494 123",
    "BMW 11427953129 15 EUR",
    "BMW 11 42 7 953 129",
    "BMW 13627792256",
    "Hyundai 26300-35505 9$",
    "Hyundai 2630035505",
    "Kia 58101-2PA70",
    "Nissan 15208-65F0E",
    "Mercedes A 000 420 30 20",
    "Mercedes A0004203020",
    "VAG 06H 115 562",
    "Lexus 48510-80442 120$ / 90$ аналог",
    "Mitsubishi MR510339",
    "Honda 15400-PLM-A02",
    "Land Rover LR051630",
    "48510-60320 Toyota 1 250 000 сум",
])
def test_typical_oem_part_numbers_are_kept(text):
    cleaned, found = scrub_personal_data(text, KNOWN)
    assert cleaned == text
    assert found == []


@pytest.mark.parametrize("text", ["Клиент Алишер Каримов просит", "Client John Smith asks", "mijoz Botir Olimov"])
def test_name_label_without_colon(text):
    cleaned, found = scrub_personal_data(text)
    assert "name" in found
    assert not any(word in cleaned for word in ("Алишер", "John", "Botir"))


def test_label_without_colon_keeps_lowercase_words():
    cleaned, _found = scrub_personal_data("клиент просит оригинал 48510-60320")
    assert cleaned == "клиент просит оригинал 48510-60320"


def test_known_username_removed():
    cleaned, found = scrub_personal_data("pishite ali_buyer99 ili @ali_buyer99", ["@ali_buyer99"])
    assert "ali_buyer99" not in cleaned and "username" in found


def test_reviewer_payload_fully_scrubbed():
    text = ("zdravstvuyte Alisher, est kolodki 04465-60320 mozhet 150 ili 160, srok nedelya-poltory, "
            "zvonite 89991234567, karta 8600123456789012 tel +998901234567 vin JTMHV05J604123456")
    cleaned, _found = scrub_personal_data(text, KNOWN)
    for secret in ("Alisher", "89991234567", "8600123456789012", "998901234567", "JTMHV05J604123456"):
        assert secret not in cleaned
    assert "04465-60320" in cleaned
    assert find_personal_data(cleaned, KNOWN) == []


def test_scrub_is_idempotent_for_guard():
    text = "Ism: Alisher, tel 901234567, @supplier_dxb, ali@mail.uz, https://t.me/x_shop 48510-60320 85$"
    cleaned, _found = scrub_personal_data(text, KNOWN)
    assert scrub_personal_data(cleaned, KNOWN) == (cleaned, [])


# --- 6. Oxirgi himoya va barcha AI yo'llari ---------------------------------------------------------


def test_guard_refuses_provider_call_when_personal_data_left(monkeypatch, ai_on):  # noqa: F811
    recorder = Recorder(chat_payload(json.dumps(GOOD_ITEMS)))
    monkeypatch.setattr(providers, "urlopen", recorder)
    with pytest.raises(services.AIUnavailable) as exc:
        services.run_ai_task(
            "supplier_parse", services.SUPPLIER_SYSTEM_PROMPT, "Alisher " + HARD_TEXT, services.SUPPLIER_SCHEMA,
            lambda data: data, known_values=KNOWN,
        )
    assert exc.value.code == "personal_data"
    with pytest.raises(services.AIUnavailable):
        services.run_ai_task(
            "supplier_parse", services.SUPPLIER_SYSTEM_PROMPT, "zvonite 89991234567 " + HARD_TEXT,
            services.SUPPLIER_SCHEMA, lambda data: data,
        )
    assert recorder.requests == []
    assert not AIUsage.objects.exists()


def test_parse_message_sends_no_known_name_or_foreign_phone(monkeypatch, ai_on):  # noqa: F811
    recorder = Recorder(chat_payload(json.dumps(GOOD_ITEMS)))
    monkeypatch.setattr(providers, "urlopen", recorder)
    text = "Alisher aka uchun, zvonite 89991234567, 8 (999) 123-45-67, 0501234567\n" + HARD_TEXT
    services.parse_message(text, known_values=KNOWN)
    sent = json.dumps(recorder.requests[0]["body"], ensure_ascii=False)
    for secret in ("Alisher", "89991234567", "123-45-67", "0501234567"):
        assert secret not in sent


def test_normalize_description_scrubs_known_values(monkeypatch, ai_on):  # noqa: F811
    recorder = Recorder(chat_payload(json.dumps({"concepts": ["radiator"], "terms": []})))
    monkeypatch.setattr(providers, "urlopen", recorder)
    services.normalize_description("Alisher akaga sovutgich qurilmasi 901234567", allow_ai=True, known_values=KNOWN)
    sent = json.dumps(recorder.requests[0]["body"], ensure_ascii=False)
    assert "Alisher" not in sent and "901234567" not in sent


@pytest.fixture
def staff_client(client, manager_user):
    client.force_login(manager_user)
    return client


def test_find_in_catalog_passes_customer_data_to_ai(monkeypatch, ai_on, staff_client, inquiry):  # noqa: F811
    """"Katalogdan topish": mijoz yozgan nomdagi ismi / telefoni / VIN AI'ga ketmaydi."""
    recorder = Recorder(chat_payload(json.dumps({"concepts": [], "terms": []})))
    monkeypatch.setattr(providers, "urlopen", recorder)
    customer = inquiry.customer
    customer.name = "Alisher Karimov"
    customer.save(update_fields=["name"])
    item = inquiry.items.get(name="Moy filtri")
    item.name = f"Karimovga qwrtzx, {inquiry.vin}, tel 90 123 45 67"
    item.save(update_fields=["name"])
    response = staff_client.get(reverse("manager:assistant_catalog", kwargs={"item_pk": item.pk}))
    assert response.status_code == 200
    sent = json.dumps(recorder.requests[0]["body"], ensure_ascii=False)
    for secret in ("Karimov", inquiry.vin, "123 45 67"):
        assert secret not in sent


# --- 13. Parser ---------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def index():
    return build_brand_index()


@pytest.mark.parametrize("text, lead", [
    ("Toyota 04465-60320 original 45$ srok 7-10 dney, Dubai", (7, 10)),
    ("48510-60320 Toyota 85$ 7-10 dnei", (7, 10)),
    ("48510-60320 Toyota 85$ 2 nedeli", (14, 14)),
    ("48510-60320 Toyota 85$ 1-2 nedeli", (7, 14)),
    ("48510-60320 Toyota 85$ 7-10 kun", (7, 10)),
    ("48510-60320 Toyota 85$ srok 12", (12, 12)),
    ("48510-60320 Toyota 85$ srok postavki 5-7", (5, 7)),
])
def test_latin_russian_lead_times(index, text, lead):
    (cand,) = parse_supplier_message(text, index)
    assert (cand.lead_time_min, cand.lead_time_max) == lead
    assert cand.price is not None


def test_original_and_analog_prices_on_one_line(index):
    result = parse_supplier_message("LR051630 Land Rover 120$ / 90$ аналог", index)
    assert [(c.part_number, str(c.price), c.currency, c.kind) for c in result] == [
        ("LR051630", "120", "USD", "original"),
        ("LR051630", "90", "USD", "analog"),
    ]


def test_original_and_analog_words_before_prices(index):
    result = parse_supplier_message("48510-60320 оригинал 210$, аналог 95$", index)
    assert [(str(c.price), c.kind) for c in result] == [("210", "original"), ("95", "analog")]


def test_two_prices_without_condition_word_stay_one_candidate(index):
    (cand,) = parse_supplier_message("48510-60320 Toyota 120$ / 90$", index)
    assert str(cand.price) == "120" and "+ 90 USD" in cand.notes
