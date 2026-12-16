"""Narx formulalari (docs/04-malumotlar-modeli.md, 4.2-band).

Qism narxi va chet eldan olib kelish narxi **alohida** (biznes egasi qarori, 2026-12-16):

    qism sotuv narxi (1 dona) = (tannarx × kurs) + ustama − ustaxona chegirmasi, so'mga yuqoriga yaxlitlanadi;
    olib kelish narxi (butun qator uchun) = menejer kiritadi; bo'sh qoldirilsa — olib kelish xarajatiga teng
                                           (yaxlitlangan). Xarajat og'irlik bo'yicha taklif qilinishi mumkin:
                                           og'irlik × soni × 1 kg narxi (CountryLogistics) × kurs.

Ustama foizi narx qoidasidan (PriceRule) yoki sozlamadagi standart qiymatdan olinadi.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from apps.core.models import BusinessSettings
from apps.core.utils import round_up_to


@dataclass
class PriceCalculation:
    cost_uzs: int  # tannarx so'mda (1 dona), olib kelishsiz
    markup_uzs: int
    discount_uzs: int
    sale_price: int  # mijozga qism narxi (1 dona), yaxlitlangan
    profit: int  # 1 dona bo'yicha foyda (qism)


def calculate_price(
    cost,
    rate,
    markup_percent=0,
    min_profit: int = 0,
    discount_percent=0,
    rounding: int | None = None,
) -> PriceCalculation:
    """Qism narxi (1 dona). Olib kelish narxi bu yerga KIRMAYDI — u variantda alohida summa."""
    cost = Decimal(str(cost or 0))
    rate = Decimal(str(rate or 0))
    markup_percent = Decimal(str(markup_percent or 0))
    discount_percent = Decimal(str(discount_percent or 0))
    if rounding is None:
        rounding = BusinessSettings.get().price_rounding

    cost_uzs = int((cost * rate).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    markup = int((Decimal(cost_uzs) * markup_percent / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    if markup < min_profit:
        markup = int(min_profit)
    gross = cost_uzs + markup
    discount = int((Decimal(gross) * discount_percent / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    sale = round_up_to(gross - discount, rounding)
    return PriceCalculation(
        cost_uzs=cost_uzs,
        markup_uzs=markup,
        discount_uzs=discount,
        sale_price=sale,
        profit=sale - cost_uzs,
    )


@dataclass
class ShippingCalculation:
    cost: int  # ichki: kargo xarajati (butun qator), so'm
    price: int  # mijozga olib kelish narxi (butun qator), so'm
    cost_auto: bool  # xarajat og'irlik bo'yicha taklifdan olindi
    price_auto: bool  # narx xarajatdan avtomatik olindi
    suggested_cost: int | None  # og'irlik bo'yicha taklif (bo'lsa)
    logistics: object = None  # CountryLogistics yozuvi (bo'lsa)
    logistics_rate: Decimal | None = None
    logistics_error: str = ""  # taklif hisoblanmadi: sabab (ko'rsatish uchun)

    @property
    def profit(self) -> int:
        return self.price - self.cost


def default_shipping_price(shipping_cost: int, rounding: int | None = None) -> int:
    """Menejer olib kelish narxini kiritmasa: xarajatga teng, `price_rounding` ga yuqoriga yaxlitlangan."""
    shipping_cost = int(shipping_cost or 0)
    if shipping_cost <= 0:
        return 0
    if rounding is None:
        rounding = BusinessSettings.get().price_rounding
    return round_up_to(shipping_cost, rounding)


def suggest_shipping_cost(country: str, weight_kg, quantity: int = 1):
    """Og'irlik bo'yicha olib kelish xarajati taklifi (so'm): og'irlik × soni × 1 kg narxi × kurs.

    Qaytaradi: (summa yoki None, logistika yozuvi yoki None, kurs yoki None, xato matni)."""
    from django.utils.translation import gettext as _

    from .models import CountryLogistics, CurrencyRate

    if not weight_kg or not country:
        return None, None, None, ""
    logistics = CountryLogistics.objects.filter(country=country).first()
    if logistics is None:
        return None, None, None, _("No shipping rate per kg is set for this country.")
    rate = CurrencyRate.latest(logistics.currency)
    if rate is None:
        return None, logistics, None, _("No rate entered for %(currency)s. Add today's rate first.") % {
            "currency": logistics.currency
        }
    amount = Decimal(str(weight_kg)) * max(int(quantity or 1), 1) * logistics.cost_per_kg * rate
    return int(amount.quantize(Decimal(1), rounding=ROUND_HALF_UP)), logistics, rate, ""


def calculate_shipping(
    shipping_cost=None,
    shipping_price=None,
    weight_kg=None,
    country: str = "",
    quantity: int = 1,
    rounding: int | None = None,
) -> ShippingCalculation:
    """Olib kelish xarajati va narxi (butun qator). `None` — menejer kiritmagan (avtomatik qiymat olinadi).

    - xarajat: kiritilgan bo'lsa — o'zi; bo'lmasa og'irlik bo'yicha taklif; u ham bo'lmasa — 0;
    - narx: kiritilgan bo'lsa (0 ham) — o'zi; bo'lmasa xarajat, `price_rounding` ga yuqoriga yaxlitlangan.
    """
    suggested, logistics, rate, error = suggest_shipping_cost(country, weight_kg, quantity)
    cost_auto = shipping_cost is None and suggested is not None
    if shipping_cost is None:
        shipping_cost = suggested or 0
    price_auto = shipping_price is None
    if shipping_price is None:
        shipping_price = default_shipping_price(shipping_cost, rounding)
    return ShippingCalculation(
        cost=int(shipping_cost),
        price=int(shipping_price),
        cost_auto=cost_auto,
        price_auto=price_auto,
        suggested_cost=suggested,
        logistics=logistics,
        logistics_rate=rate,
        logistics_error=error,
    )
