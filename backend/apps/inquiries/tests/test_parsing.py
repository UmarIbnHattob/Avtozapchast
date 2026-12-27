"""Erkin matndan avtomobil va qismlarni ajratish."""

import pytest

from apps.inquiries.parsing import parse_parts, parse_vehicle

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(("text", "vin", "rest"), [
    ("JTMHV05J604123456", "JTMHV05J604123456", ""),
    ("jtmhv05j6 04123456", "JTMHV05J604123456", ""),
    ("VIN: JTMHV05J604123456", "JTMHV05J604123456", ""),
    ("vin jtmhv05j6 0412 3456", "JTMHV05J604123456", ""),
    ("GRS200-1234567", "GRS200-1234567", ""),
    ("JTMHV05J60412345", "JTMHV05J60412345", ""),  # bitta belgi tushib qolgan — menejer aniqlashtiradi
    ("Lexus GX470 JTMHV05J604123456", "JTMHV05J604123456", "Lexus GX470"),
    ("Hino 500, 2012", "", "Hino 500, 2012"),
    ("Mercedes-Benz E200 2015", "", "Mercedes-Benz E200 2015"),
    ("Chevrolet Malibu 2", "", "Chevrolet Malibu 2"),
    ("Нексия 3", "", "Нексия 3"),
    ("", "", ""),
])
def test_parse_vehicle(text, vin, rest):
    result = parse_vehicle(text)
    assert (result["vin"], result["vehicle_text"]) == (vin, rest)


def test_parse_vehicle_finds_make_model_year(make_model):
    make, model = make_model
    result = parse_vehicle(f"{make.name.upper()}, {model.name} 2016 JTMHV05J604123456")
    assert (result["make_id"], result["model_id"], result["year"]) == (make.pk, model.pk, 2016)
    assert result["vin"] == "JTMHV05J604123456"


@pytest.mark.parametrize(("line", "name", "number", "qty"), [
    ("Amortizator KYB (48510-60320)", "Amortizator KYB", "48510-60320", 1),
    ("Amortizator (48510-60320) 2 dona", "Amortizator", "48510-60320", 2),
    ("Амортизатор 2 дона", "Амортизатор", "", 2),
    ("Fara (chap tomon)", "Fara (chap tomon)", "", 1),
    ("Fara (2015-2018)", "Fara (2015-2018)", "", 1),
])
def test_parse_parts_bracket_number(line, name, number, qty):
    assert parse_parts(line) == [{"name": name, "part_number": number, "quantity": qty}]
