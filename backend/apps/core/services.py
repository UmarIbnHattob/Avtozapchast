"""Sozlamalarga bog'liq hisob-kitoblar: muddat oralig'i."""

import datetime as dt

from django.utils import timezone

from .models import BusinessSettings, Holiday
from .utils import add_business_days


def holiday_dates(start: dt.date, end: dt.date) -> set:
    return set(Holiday.objects.filter(date__gte=start, date__lte=end).values_list("date", flat=True))


def lead_time_range(
    start: dt.date | None = None, settings: BusinessSettings | None = None, min_days: int | None = None,
    max_days: int | None = None,
):
    """Olib kelish muddati: `start` (oldindan to'lov qabul qilingan kun) dan
    5–21 ish kuni (sozlamadan yoki berilgan `min_days`/`max_days`), dam olish va bayram kunlarisiz.
    (eng erta, eng kech) sanalarni qaytaradi."""
    settings = settings or BusinessSettings.get()
    start = start or timezone.localdate()
    min_days = settings.lead_time_min_days if min_days is None else min_days
    max_days = settings.lead_time_max_days if max_days is None else max_days
    max_days = max(min_days, max_days)
    # Bayramlarni oldindan yetarli oraliqda olamiz (har 5 kunga kamida 2 dam olish + bayramlar)
    horizon = start + dt.timedelta(days=max_days * 3 + 60)
    holidays = holiday_dates(start, horizon)
    earliest = add_business_days(start, min_days, holidays, settings.saturday_is_workday)
    latest = add_business_days(start, max_days, holidays, settings.saturday_is_workday)
    return earliest, latest


def return_deadline(handed_over: dt.date, settings: BusinessSettings | None = None) -> dt.date:
    """Qaytarish muddatining oxirgi kuni (topshirilgan kundan boshlab)."""
    settings = settings or BusinessSettings.get()
    if settings.return_period_business_days:
        horizon = handed_over + dt.timedelta(days=settings.return_period_days * 3 + 30)
        holidays = holiday_dates(handed_over, horizon)
        return add_business_days(handed_over, settings.return_period_days, holidays, settings.saturday_is_workday)
    return handed_over + dt.timedelta(days=settings.return_period_days)
