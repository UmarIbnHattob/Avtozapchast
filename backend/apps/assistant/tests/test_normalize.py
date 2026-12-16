"""Mijoz yozgan qism nomini normallashtirish: sinonimlar, kirill↔lotin, katalogdan taklif."""

import pytest

from apps.assistant.normalize import (
    catalog_suggestions, cyrillic_to_latin, expand_search_terms, normalize_part_description,
)


@pytest.mark.parametrize("text, key", [
    ("old amortizator", "amortizator"),
    ("Амортизатор передний левый", "amortizator"),
    ("амортизаторы", "amortizator"),
    ("amortizatr lend kruzer 200", "amortizator"),
    ("front shock absorber", "amortizator"),
    ("kolodka oldi", "brake_pads"),
    ("тормозные колодки", "brake_pads"),
    ("brake pads", "brake_pads"),
    ("радиатор охлаждения", "radiator"),
    ("generator", "generator"),
    ("генератор", "generator"),
    ("alternator", "generator"),
    ("стартер", "starter"),
    ("moy filtri", "oil_filter"),
    ("масляный фильтр", "oil_filter"),
    ("воздушный фильтр", "air_filter"),
    ("салонный фильтр", "cabin_filter"),
    ("фильтр", "filter"),
    ("свечи зажигания", "spark_plug"),
    ("ступица задняя", "hub"),
    ("шаровая опора", "ball_joint"),
    ("помпа", "water_pump"),
    ("ремень ГРМ", "timing_belt"),
    ("зеркало левое", "mirror"),
    ("кўзгу чап", "mirror"),
])
def test_concepts(text, key):
    keys = [c["key"] for c in normalize_part_description(text).concepts]
    assert key in keys


def test_specific_filter_hides_generic():
    keys = [c["key"] for c in normalize_part_description("масляный фильтр").concepts]
    assert keys == ["oil_filter"]


def test_search_terms_in_all_languages():
    result = normalize_part_description("amortizatr")
    assert {"Amortizator", "Амортизатор", "Shock absorber"} <= set(result.search_terms)
    terms = expand_search_terms("колодки")
    assert terms[0] == "колодки"
    assert "Brake pads" in terms and "Tormoz kolodkasi" in terms


def test_vehicle_and_part_number_hints():
    result = normalize_part_description("ленд крузер 200 амортизатор 48510-60320")
    assert "Toyota Land Cruiser" in result.vehicles
    assert "4851060320" in result.part_numbers


def test_unknown_text():
    result = normalize_part_description("qandaydir detal")
    assert result.concepts == [] and result.is_empty


def test_cyrillic_to_latin():
    assert cyrillic_to_latin("фильтр") == "filtr"
    assert cyrillic_to_latin("Шаровая") == "Sharovaya"


@pytest.mark.django_db
def test_catalog_suggestions_by_synonym_and_number(catalog_part, other_part):
    # catalog_part: "Old tormoz kolodkasi" (Toyota 04465-60320); other_part: "Brake pads Bosch"
    _normalized, parts = catalog_suggestions("тормозные колодки")
    assert {p.pk for p in parts} == {catalog_part.pk, other_part.pk}
    _normalized, parts = catalog_suggestions("04465-60320")
    assert [p.pk for p in parts] == [catalog_part.pk]
    _normalized, parts = catalog_suggestions("salom")
    assert parts == []
