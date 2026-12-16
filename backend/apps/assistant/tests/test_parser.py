"""Qoida asosidagi parser: real hayotga yaqin aralash xabarlar (RU / EN / UZ), bir nechta qism, turli valyuta yozuvlari."""

from decimal import Decimal

import pytest

from apps.assistant.parser import (
    Candidate, build_brand_index, needs_ai, parse_number, parse_supplier_message,
)

INDEX = build_brand_index()


def parse(text):
    return parse_supplier_message(text, INDEX)


def one(text):
    result = parse(text)
    assert len(result) == 1, [c.to_dict() for c in result]
    return result[0]


# (xabar, kutilgan maydonlar) — har biri bitta nomzod
SINGLE = [
    ("48510-60320 Toyota 85$ 7-10 days",
     {"part_number": "48510-60320", "brand": "Toyota", "price": "85", "currency": "USD", "lead": (7, 10),
      "kind": "original"}),
    ("KYB 339101 — $62, аналог, 5-7 дней",
     {"part_number": "339101", "brand": "KYB", "price": "62", "currency": "USD", "lead": (5, 7), "kind": "analog"}),
    ("04465-60320 TOYOTA ORIGINAL 1 250 AED DXB stock 3 days",
     {"part_number": "04465-60320", "brand": "Toyota", "price": "1250", "currency": "AED", "lead": (3, 3),
      "kind": "original", "country": "AE"}),
    ("Амортизатор передний 48510-60320 Toyota оригинал 1 250 руб, срок 7–10 дней",
     {"part_number": "48510-60320", "price": "1250", "currency": "RUB", "lead": (7, 10), "kind": "original"}),
    ("Price for 52119-0K961: 300 dhs, used, from Dubai, 2 weeks",
     {"part_number": "52119-0K961", "price": "300", "currency": "AED", "lead": (14, 14), "kind": "used",
      "country": "AE"}),
    ("Bosch 0986494123 - 1,250.00 USD x2",
     {"part_number": "0986494123", "brand": "Bosch", "price": "1250", "currency": "USD", "quantity": 2,
      "kind": "analog"}),
    ("Narxi 85 dollar, 48510-60320, original, 10 kun",
     {"part_number": "48510-60320", "price": "85", "currency": "USD", "lead": (10, 10), "kind": "original"}),
    ("31170-TA0-A01 Honda ¥450 Guangzhou 15-20 days",
     {"part_number": "31170-TA0-A01", "brand": "Honda", "price": "450", "currency": "CNY", "lead": (15, 20),
      "country": "CN"}),
    ("0 986 494 123 Bosch 45 евро 7 рабочих дней",
     {"part_number": "0 986 494 123", "brand": "Bosch", "price": "45", "currency": "EUR", "lead": (7, 7)}),
    ("A 000 420 30 20 Mercedes 120 000 so'm",
     {"part_number": "A 000 420 30 20", "brand": "Mercedes-Benz", "price": "120000", "currency": "UZS"}),
    ("Тойота 48510-60320 оригинал 1500р 1-2 недели",
     {"part_number": "48510-60320", "brand": "Toyota", "price": "1500", "currency": "RUB", "lead": (7, 14)}),
    ("Есть контрактный двигатель 19000-31B40 Lexus, цена 2 450 $, Москва, 3-5 дней",
     {"part_number": "19000-31B40", "brand": "Lexus", "price": "2450", "currency": "USD", "kind": "used",
      "country": "RU", "lead": (3, 5)}),
    ("90919-02258 Denso катушка 85 дол 2шт",
     {"part_number": "90919-02258", "brand": "Denso", "price": "85", "currency": "USD", "quantity": 2}),
    ("AED 300 - 87910-0K400 mirror genuine, Sharjah",
     {"part_number": "87910-0K400", "price": "300", "currency": "AED", "kind": "original", "country": "AE"}),
    ("Hyundai/Kia Mobis 58101-2PA70 колодки 1 200 000 сум, 12-15 ish kuni",
     {"part_number": "58101-2PA70", "price": "1200000", "currency": "UZS", "lead": (12, 15)}),
    ("Lemforder 3527101 рычаг 85,50 EUR, срок 7-10",
     {"part_number": "3527101", "brand": "Lemförder", "price": "85.50", "currency": "EUR", "lead": (7, 10),
      "kind": "analog"}),
    ("MR992321 Mitsubishi 12.5$ in stock DXB",
     {"part_number": "MR992321", "brand": "Mitsubishi", "price": "12.5", "currency": "USD", "country": "AE"}),
    ("16400-JN30A radiator nissan 1.250 AED",
     {"part_number": "16400-JN30A", "brand": "Nissan", "price": "1250", "currency": "AED"}),
    ("Китай, аналог для Toyota: 48510-60320 — 180 юаней, 15-20 дней",
     {"part_number": "48510-60320", "price": "180", "currency": "CNY", "kind": "analog", "country": "CN",
      "lead": (15, 20)}),
    ("KYB 339101 for Toyota $55",
     {"part_number": "339101", "brand": "KYB", "price": "55", "currency": "USD"}),
    ("asl Toyota 04152-YZZA1 narxi 12 usd, 1 hafta",
     {"part_number": "04152-YZZA1", "brand": "Toyota", "price": "12", "currency": "USD", "lead": (7, 7),
      "kind": "original"}),
]


@pytest.mark.parametrize("text, expected", SINGLE, ids=[f"single-{i}" for i in range(len(SINGLE))])
def test_single_part_messages(text, expected):
    cand = one(text)
    assert cand.part_number == expected["part_number"]
    if "brand" in expected:
        assert cand.brand == expected["brand"]
    if "price" in expected:
        assert cand.price == Decimal(expected["price"])
        assert cand.currency == expected["currency"]
    if "lead" in expected:
        assert (cand.lead_time_min, cand.lead_time_max) == expected["lead"]
    if "kind" in expected:
        assert cand.kind == expected["kind"]
    if "country" in expected:
        assert cand.country == expected["country"]
    if "quantity" in expected:
        assert cand.quantity == expected["quantity"]


def test_multi_line_numbered_list():
    text = "1) 04152-YZZA1 Toyota 12$\n2) 90915-YZZD4 Toyota 9.5$\n3) 17801-0H050 Denso 14 usd"
    result = parse(text)
    assert [c.part_number for c in result] == ["04152-YZZA1", "90915-YZZD4", "17801-0H050"]
    assert [c.price for c in result] == [Decimal("12"), Decimal("9.5"), Decimal("14")]
    assert {c.currency for c in result} == {"USD"}
    assert [c.brand for c in result] == ["Toyota", "Toyota", "Denso"]
    assert [c.kind for c in result] == ["original", "original", "analog"]


def test_header_currency_and_footer_lead_time_apply_to_all():
    text = "Цены в AED\n48510-60320 Toyota 320\n48520-60320 Toyota 330\nсрок 5-7 дней, оригинал"
    result = parse(text)
    assert [(c.part_number, c.price, c.currency) for c in result] == [
        ("48510-60320", Decimal("320"), "AED"), ("48520-60320", Decimal("330"), "AED"),
    ]
    assert all((c.lead_time_min, c.lead_time_max) == (5, 7) for c in result)
    assert all(c.kind == "original" for c in result)


def test_two_parts_on_one_line_with_own_prices():
    result = parse("48510-60320 85$, 48520-60320 90$")
    assert [(c.part_number, c.price) for c in result] == [
        ("48510-60320", Decimal("85")), ("48520-60320", Decimal("90")),
    ]


def test_shared_price_on_one_line():
    result = parse("48510-60320 / 48520-60320 по 85$")
    assert [c.part_number for c in result] == ["48510-60320", "48520-60320"]
    assert all(c.price == Decimal("85") and c.currency == "USD" for c in result)


def test_price_on_next_line():
    text = "1. 48510-60320\nToyota, 85$, 7-10 days\n2. 339101\nKYB 60$"
    result = parse(text)
    assert [(c.part_number, c.brand, c.price) for c in result] == [
        ("48510-60320", "Toyota", Decimal("85")), ("339101", "KYB", Decimal("60")),
    ]
    assert (result[0].lead_time_min, result[0].lead_time_max) == (7, 10)


def test_uzbek_mixed_message_with_delivery_price_ignored():
    text = "Assalomu alaykum. 48510-60320 Toyota original 95$, dostavka 10$, 2 hafta"
    cand = one(text)
    assert cand.price == Decimal("95")
    assert (cand.lead_time_min, cand.lead_time_max) == (14, 14)


def test_english_supplier_table():
    text = (
        "Part No | Brand | Price | ETA\n"
        "04465-60320 | TOYOTA | USD 45.00 | 5-7 days\n"
        "04466-60160 | TOYOTA | USD 38.50 | 5-7 days\n"
        "0986494123 | BOSCH | USD 21.00 | 10 days"
    )
    result = parse(text)
    assert [c.part_number for c in result] == ["04465-60320", "04466-60160", "0986494123"]
    assert [c.price for c in result] == [Decimal("45.00"), Decimal("38.50"), Decimal("21.00")]
    assert [c.brand for c in result] == ["Toyota", "Toyota", "Bosch"]
    assert [(c.lead_time_min, c.lead_time_max) for c in result] == [(5, 7), (5, 7), (10, 10)]


def test_dates_years_and_vin_are_not_part_numbers():
    text = "16.12.2026 Land Cruiser 2015, VIN JTMHV05J604123456 — 48510-60320 85$"
    result = parse(text)
    assert [c.part_number for c in result] == ["48510-60320"]


def test_no_part_number_but_price():
    result = parse("Есть, 120$, 10 дней")
    assert len(result) == 1
    assert result[0].part_number == ""
    assert result[0].price == Decimal("120")
    assert needs_ai(result)


def test_empty_and_noise():
    assert parse("") == []
    assert parse("Привет! Сейчас уточню и напишу.") == []


def test_brand_from_database_list():
    index = build_brand_index([("Masuma", False), ("Sangsin Brake", False)])
    result = parse_supplier_message("Sangsin Brake SP1401 12$", index)
    assert result[0].brand == "Sangsin Brake"
    assert result[0].kind == "analog"


def test_duplicate_numbers_are_merged():
    result = parse("48510-60320 Toyota 85$\n48510-60320 Toyota 85$")
    assert len(result) == 1


def test_parse_number_variants():
    assert parse_number("1 250") == Decimal("1250")
    assert parse_number("1,250.00") == Decimal("1250.00")
    assert parse_number("1.250") == Decimal("1250")
    assert parse_number("85,50") == Decimal("85.50")
    assert parse_number("85.5") == Decimal("85.5")
    assert parse_number("1.250.000,50") == Decimal("1250000.50")
    assert parse_number("0") is None


def test_confidence_and_needs_ai():
    good = parse("48510-60320 Toyota 85$ 7-10 days")
    assert good[0].overall >= 0.8 and good[0].confidence_level == "high"
    assert not needs_ai(good)
    weak = parse("48510-60320")
    assert weak[0].price is None
    assert needs_ai(weak)
    assert needs_ai([])


def test_form_values_and_roundtrip():
    cand = one("KYB 339101 — $62.50, аналог, 5-7 дней")
    values = cand.form_values("q7")
    assert values == {
        "q7-part_number": "339101", "q7-brand_name": "KYB", "q7-cost": "62.5", "q7-currency": "USD",
        "q7-lead_time_min": "5", "q7-lead_time_max": "7", "q7-kind": "analog",
    }
    assert Candidate.from_dict(cand.to_dict()).form_values("q7") == values


def test_model_and_engine_codes_are_not_part_numbers():
    text = "Добрый день! На LC200 1VD-FTV есть 48510-69655 оригинал 210$ и аналог KYB 341482 — 95$. Срок 10-14 дней."
    result = parse(text)
    assert [(c.part_number, c.price, c.kind) for c in result] == [
        ("48510-69655", Decimal("210"), "original"), ("341482", Decimal("95"), "analog"),
    ]
    assert result[1].brand == "KYB" and result[0].brand == ""


def test_slash_separated_parts_keep_own_prices():
    result = parse("GRJ200 1GR-FE: 17801-31120 filter 8$ / 23300-31100 fuel filter 25$ ; dubai stock")
    assert [(c.part_number, c.price) for c in result] == [
        ("17801-31120", Decimal("8")), ("23300-31100", Decimal("25")),
    ]


def test_footer_with_cargo_price_is_shared_and_not_a_part_price():
    text = (
        "Total: 2 items\n1. 48510-60320 Toyota — 1 250,00 AED\n2. 48520-60320 Toyota — 1 300,00 AED\n"
        "Delivery to Tashkent 7-10 days by air, cargo 5$/kg"
    )
    result = parse(text)
    assert [(c.price, c.currency) for c in result] == [(Decimal("1250.00"), "AED"), (Decimal("1300.00"), "AED")]
    assert all((c.lead_time_min, c.lead_time_max) == (7, 10) for c in result)


def test_quantities_with_units():
    result = parse("Price list\n04152-YZZA1 x 10pcs — $6.20\n90915-YZZD4 x 5pcs — $7.10")
    assert [(c.quantity, c.price) for c in result] == [(10, Decimal("6.20")), (5, Decimal("7.10"))]
    assert all(not c.notes for c in result)
