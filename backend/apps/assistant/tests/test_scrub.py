"""Shaxsiy ma'lumotni tozalash: AI'ga faqat yetkazib beruvchi xabari matni ketadi."""

import pytest

from apps.assistant.parser import build_brand_index, parse_supplier_message
from apps.assistant.scrub import scrub_personal_data


@pytest.mark.parametrize("text, kind, secret", [
    ("Звоните +998 90 123-45-67", "phone", "123-45-67"),
    ("tel: 901234567, 85$", "phone", "901234567"),
    ("WhatsApp +971501234567", "phone", "501234567"),
    ("+7 (999) 123 45 67 Москва", "phone", "123 45 67"),
    ("998901234567 ga yozing", "phone", "998901234567"),
    ("(90) 123-45-67", "phone", "123-45-67"),
    ("mail: ali.valiyev@gmail.com", "email", "gmail"),
    ("пишите @supplier_dxb", "username", "supplier_dxb"),
    ("https://t.me/autoparts_uz", "username", "autoparts_uz"),
    ("karta 8600 1234 5678 9012", "card", "5678"),
    ("card 4111111111111111", "card", "4111111111111111"),
    ("VIN JTMHV05J604123456", "vin", "JTMHV05J604123456"),
    ("Имя: Иван Петров, 85$", "name", "Иван"),
    ("Mijoz: Alisher Karimov", "name", "Alisher"),
    ("see https://example.com/order?id=55", "link", "example.com"),
])
def test_personal_data_removed(text, kind, secret):
    cleaned, found = scrub_personal_data(text)
    assert kind in found
    assert secret not in cleaned


def test_known_customer_values_removed():
    text = "Для Alisher (+998 90 123 45 67), 48510-60320 Toyota 85$"
    cleaned, found = scrub_personal_data(text, known_values=["Alisher", "+998901234567"])
    assert "Alisher" not in cleaned
    assert "123 45 67" not in cleaned
    assert {"name", "phone"} <= set(found)
    assert "48510-60320" in cleaned


@pytest.mark.parametrize("text", [
    "Bosch 0986494123 45$",
    "0 986 494 123 Bosch",
    "A 000 420 30 20 Mercedes",
    "48510-60320 Toyota 1 250 000 сум",
    "1K0 615 301 AA VAG 120 EUR",
    "04152-YZZA1 12$ 7-10 days",
])
def test_part_numbers_and_prices_are_kept(text):
    cleaned, found = scrub_personal_data(text)
    assert cleaned == text
    assert found == []


def test_scrubbed_text_still_parses():
    text = "Ali, +998 90 123 45 67\n48510-60320 Toyota 85$ 7-10 days\n@supplier"
    cleaned, _found = scrub_personal_data(text)
    result = parse_supplier_message(cleaned, build_brand_index())
    assert [c.part_number for c in result] == ["48510-60320"]
    assert "[phone]" not in result[0].notes and all("998" not in note for note in result[0].notes)
