import datetime as dt

import pytest

from apps.core.models import BusinessSettings, Counter, Holiday
from apps.core.services import lead_time_range, return_deadline
from apps.core.utils import (
    add_business_days,
    clean_part_number,
    clean_social_username,
    format_amount,
    is_valid_vin,
    latin_to_cyrillic,
    normalize_phone,
    normalize_vin,
    percent_of,
    round_up_to,
    social_handle,
)


@pytest.mark.parametrize("raw,expected", [
    ("autozapchast_uz", "autozapchast_uz"), (" @autozapchast_uz ", "autozapchast_uz"),
    ("https://t.me/autozapchast_uz", "autozapchast_uz"), ("t.me/@autozapchast_uz/", "autozapchast_uz"),
    ("https://www.instagram.com/auto.zapchast/?igsh=abc123", "auto.zapchast"), ("+998 90 123-45-67", "+998901234567"), ("https://t.me/+998901234567", "+998901234567"),
    ("", ""), (None, ""),
])
def test_clean_social_username(raw, expected):
    assert clean_social_username(raw) == expected


def test_social_handle():
    assert [social_handle(v) for v in ("nom", "+998901234567", "", None)] == ["@nom", "+998901234567", "", ""]


@pytest.mark.django_db
def test_contact_links_survive_full_url_in_settings(client):
    obj = BusinessSettings.get()
    obj.telegram_username = "https://t.me/autozapchast_uz"
    obj.save()
    html = client.get("/aloqa/").content.decode()
    assert 'href="https://t.me/autozapchast_uz"' in html and "t.me/https" not in html


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("04465-60320", "0446560320"),
        (" 1k0 615 301 aa ", "1K0615301AA"),
        ("A.000/420.98-20", "A0004209820"),
        ("", ""),
        (None, ""),
    ],
)
def test_clean_part_number(raw, expected):
    assert clean_part_number(raw) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("90 123 45 67", "+998901234567"),
        ("+998 (90) 123-45-67", "+998901234567"),
        ("998901234567", "+998901234567"),
        ("+7 912 345 67 89", "+79123456789"),
        ("12345", ""),
        ("", ""),
    ],
)
def test_normalize_phone(raw, expected):
    assert normalize_phone(raw) == expected


def test_vin():
    assert normalize_vin(" jtmhv05j 604123456 ") == "JTMHV05J604123456"
    assert is_valid_vin("JTMHV05J604123456")
    assert is_valid_vin("GRS200-1234567")  # Yaponiya kuzov raqami
    assert not is_valid_vin("AB")


def test_money_helpers():
    assert percent_of(10_000_000, 30) == 3_000_000
    assert percent_of(333, 30) == 100  # 99.9 → 100
    assert round_up_to(1_234_001, 1000) == 1_235_000
    assert round_up_to(1_234_000, 1000) == 1_234_000
    assert format_amount(1234567) == "1 234 567"


def test_add_business_days_skips_weekends_and_holidays():
    friday = dt.date(2026, 12, 18)
    assert add_business_days(friday, 1, set(), False) == dt.date(2026, 12, 21)  # dushanba
    assert add_business_days(friday, 1, set(), True) == dt.date(2026, 12, 19)  # shanba ish kuni
    holiday = {dt.date(2026, 12, 21)}
    assert add_business_days(friday, 1, holiday, False) == dt.date(2026, 12, 22)


@pytest.mark.django_db
def test_lead_time_range_uses_settings_and_holidays():
    Holiday.objects.create(date=dt.date(2027, 1, 1), name="Yangi yil")
    start = dt.date(2026, 12, 28)  # dushanba
    earliest, latest = lead_time_range(start)
    # 5 ish kuni: 29, 30, 31 dek, (1 yan bayram, 2-3 dam olish), 4, 5 yan
    assert earliest == dt.date(2027, 1, 5)
    assert latest > earliest


@pytest.mark.django_db
def test_return_deadline_calendar_and_business():
    settings = BusinessSettings.get()
    handed = dt.date(2026, 12, 18)  # juma
    assert return_deadline(handed, settings) == dt.date(2026, 12, 21)
    settings.return_period_business_days = True
    assert return_deadline(handed, settings) == dt.date(2026, 12, 23)


@pytest.mark.django_db
def test_counter_numbers_are_sequential():
    first = Counter.next_number("Z")
    second = Counter.next_number("Z")
    assert first.startswith("Z-") and first.endswith("000001")
    assert second.endswith("000002")


def test_latin_to_cyrillic():
    assert latin_to_cyrillic("O‘zbekiston") == "Ўзбекистон"
    assert latin_to_cyrillic("Shaxsiy ma'lumot") == "Шахсий маълумот"
    assert latin_to_cyrillic("ehtiyot qism") == "эҳтиёт қисм"
    assert latin_to_cyrillic("G'ildirak") == "Ғилдирак"
    assert latin_to_cyrillic("yetkazish") == "етказиш"
    assert latin_to_cyrillic("Yo‘q, yo'l, yosh") == "Йўқ, йўл, ёш"
    assert latin_to_cyrillic("Filtr, moy filtri, silindr, VIN") == "Фильтр, мой фильтри, цилиндр, VIN"
