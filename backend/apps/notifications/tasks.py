"""Celery vazifalari: xabar yuborish va davriy tozalash."""

import datetime as dt
import json
import logging
import urllib.request
from decimal import Decimal, InvalidOperation

from celery import shared_task
from django.db.models import Q
from django.utils import timezone

from . import sms, telegram

logger = logging.getLogger(__name__)


@shared_task(bind=True, autoretry_for=(telegram.TelegramError,), retry_backoff=30, max_retries=5)
def send_telegram(self, chat_id, text, buttons=None):
    return bool(telegram.send_message(chat_id, text, buttons).get("ok"))


@shared_task(bind=True, autoretry_for=(sms.SmsError,), retry_backoff=60, max_retries=3)
def send_sms(self, phone, text):
    return sms.send_sms(phone, text)


def _delete_file(field) -> bool:
    if field and field.name:
        try:
            field.storage.delete(field.name)
        except OSError:
            logger.warning("Fayl o'chirilmadi: %s", field.name)
        return True
    return False


@shared_task
def purge_expired_photos():
    """Texpasport va qism rasmlarini so'rov/buyurtma yopilgandan keyin belgilangan muddatda o'chiradi
    (docs/06: rasmlar muddat o'tgach avtomatik o'chiriladi)."""
    from apps.core.models import BusinessSettings
    from apps.inquiries.models import Inquiry
    from apps.orders.models import Order, ReturnRequest

    days = BusinessSettings.get().photo_retention_days
    cutoff = timezone.now() - dt.timedelta(days=days)
    purged = 0

    # So'rov yopilgan va unga bog'liq buyurtmalar ham yopilgan bo'lishi kerak
    active_orders = Order.objects.filter(
        Q(closed_at__isnull=True) | Q(closed_at__gt=cutoff), inquiry_id__isnull=False
    ).values_list("inquiry_id", flat=True)
    inquiries = Inquiry.objects.filter(
        closed_at__isnull=False, closed_at__lte=cutoff, photos_purged_at__isnull=True
    ).exclude(pk__in=active_orders)
    for inquiry in inquiries:
        if _delete_file(inquiry.registration_photo):
            inquiry.registration_photo = ""
            purged += 1
        for item in inquiry.items.all():
            if _delete_file(item.photo):
                item.photo = ""
                item.save(update_fields=["photo"])
                purged += 1
        inquiry.photos_purged_at = timezone.now()
        inquiry.save(update_fields=["registration_photo", "photos_purged_at"])

    returns = ReturnRequest.objects.filter(
        photos_purged_at__isnull=True, order_item__order__closed_at__lte=cutoff
    ).filter(Q(status=ReturnRequest.Status.REJECTED) | Q(status=ReturnRequest.Status.REFUNDED))
    for ret in returns:
        if _delete_file(ret.photo):
            purged += 1
        ret.photo = ""
        ret.photos_purged_at = timezone.now()
        ret.save(update_fields=["photo", "photos_purged_at"])
    logger.info("O'chirilgan rasmlar: %s", purged)
    return purged


@shared_task
def cleanup_login_tokens():
    from apps.customers.models import PhoneLoginCode, TelegramLoginToken

    cutoff = timezone.now() - dt.timedelta(days=1)
    PhoneLoginCode.objects.filter(created_at__lt=cutoff).delete()
    TelegramLoginToken.objects.filter(created_at__lt=cutoff).delete()


CBU_URL = "https://cbu.uz/uz/arkhiv-kursov-valyut/json/"


@shared_task
def update_currency_rates(force: bool = False):
    """Markaziy bank kurslarini yuklaydi — faqat sozlamada yoqilgan bo'lsa (kurs manbasi hali kelishilmagan)."""
    from apps.core.models import BusinessSettings
    from apps.suppliers.models import Currency, CurrencyRate

    if not force and not BusinessSettings.get().auto_currency_rates:
        return 0
    with urllib.request.urlopen(CBU_URL, timeout=20) as response:
        data = json.loads(response.read().decode())
    wanted = {c.value for c in Currency} - {Currency.UZS}
    saved = 0
    for row in data:
        code = row.get("Ccy")
        if code not in wanted:
            continue
        try:
            rate = Decimal(str(row["Rate"])) / Decimal(str(row.get("Nominal") or 1))
            date = dt.datetime.strptime(row["Date"], "%d.%m.%Y").date()
        except (KeyError, ValueError, InvalidOperation):
            continue
        CurrencyRate.objects.update_or_create(
            date=date, currency=code, defaults={"rate": rate, "source": CurrencyRate.Source.CBU}
        )
        saved += 1
    return saved
