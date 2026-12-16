"""Sotuv narxi formulasi (docs/04-malumotlar-modeli.md, 4.2-band):

    sotuv narxi = (tannarx × kurs) + yetkazish xarajati + ustama, so'mga yaxlitlanadi.

Ustama foizi narx qoidasidan (PriceRule) yoki sozlamadagi standart qiymatdan olinadi.
Ustaxonaga kelishilgan chegirma bo'lsa, u sotuv narxidan ayriladi.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from apps.core.models import BusinessSettings
from apps.core.utils import round_up_to


@dataclass
class PriceCalculation:
    cost_uzs: int  # tannarx so'mda (1 dona)
    delivery_uzs: int  # yetkazish xarajati (1 dona)
    landed_uzs: int  # tannarx + yetkazish
    markup_uzs: int
    discount_uzs: int
    sale_price: int  # mijozga sotuv narxi (1 dona), yaxlitlangan
    profit: int


def calculate_price(
    cost,
    rate,
    delivery_uzs: int = 0,
    markup_percent=0,
    min_profit: int = 0,
    discount_percent=0,
    rounding: int | None = None,
) -> PriceCalculation:
    cost = Decimal(str(cost or 0))
    rate = Decimal(str(rate or 0))
    markup_percent = Decimal(str(markup_percent or 0))
    discount_percent = Decimal(str(discount_percent or 0))
    if rounding is None:
        rounding = BusinessSettings.get().price_rounding

    cost_uzs = int((cost * rate).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    delivery_uzs = int(delivery_uzs or 0)
    landed = cost_uzs + delivery_uzs
    markup = int((Decimal(landed) * markup_percent / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    if markup < min_profit:
        markup = int(min_profit)
    gross = landed + markup
    discount = int((Decimal(gross) * discount_percent / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    sale = round_up_to(gross - discount, rounding)
    return PriceCalculation(
        cost_uzs=cost_uzs,
        delivery_uzs=delivery_uzs,
        landed_uzs=landed,
        markup_uzs=markup,
        discount_uzs=discount,
        sale_price=sale,
        profit=sale - landed,
    )
