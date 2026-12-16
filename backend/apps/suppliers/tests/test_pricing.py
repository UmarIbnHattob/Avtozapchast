import pytest

from apps.core.models import BusinessSettings
from apps.inquiries.services import default_markup, price_preview
from apps.suppliers.models import CurrencyRate, PriceRule
from apps.suppliers.pricing import calculate_price


def test_calculate_price_formula_without_shipping():
    # Qism narxi olib kelishsiz: 100 USD × 12 500 = 1 250 000; ustama 20% = 250 000 → 1 500 000
    calc = calculate_price(100, 12500, 20, rounding=1000)
    assert calc.cost_uzs == 1_250_000
    assert calc.markup_uzs == 250_000
    assert calc.sale_price == 1_500_000
    assert calc.profit == 250_000
    assert not hasattr(calc, "delivery_uzs")


def test_min_profit_and_rounding_and_discount():
    calc = calculate_price(10, 12500, 1, min_profit=50_000, rounding=1000)
    assert calc.markup_uzs == 50_000
    assert calc.sale_price == 175_000
    calc = calculate_price(10, 12500, 20, discount_percent=10, rounding=1000)
    # 150 000 − 15 000 = 135 000
    assert calc.sale_price == 135_000
    calc = calculate_price("10.37", 12500, 0, rounding=1000)
    assert calc.sale_price == 130_000  # 129 625 → 130 000


@pytest.mark.django_db
def test_price_rule_matching_specificity():
    from apps.catalog.models import Category

    cat = Category.objects.create(name="Tormoz", slug="tormoz")
    PriceRule.objects.create(name="Umumiy BAA", country="AE", markup_percent=15)
    PriceRule.objects.create(name="Tormoz", category=cat, markup_percent=25)
    PriceRule.objects.create(name="BAA tormoz", country="AE", category=cat, markup_percent=30)
    assert PriceRule.match("AE", cat.id).markup_percent == 30
    assert PriceRule.match("CN", cat.id).markup_percent == 25
    assert PriceRule.match("AE", None).markup_percent == 15
    assert PriceRule.match("CN", None) is None


@pytest.mark.django_db
def test_default_markup_falls_back_to_settings():
    settings = BusinessSettings.get()
    settings.default_markup_percent = 12
    settings.save()
    assert default_markup("CN") == (12, 0)


@pytest.mark.django_db
def test_price_preview_requires_rate(customer):
    result, error = price_preview(100, "AED")
    assert result is None and "AED" in error
    CurrencyRate.objects.create(date="2026-12-16", currency="AED", rate="3400")
    customer.discount_percent = 5
    result, error = price_preview(100, "AED", 10, customer=customer)
    assert error is None
    assert result["calc"].sale_price == 356_000  # 340 000 × 1.1 = 374 000 − 5% = 355 300 → 356 000
    assert CurrencyRate.latest("UZS") == 1
