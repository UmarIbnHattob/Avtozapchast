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


# Hech qachon yopilmagan (tashlab ketilgan) so'rovlar: oxirgi o'zgarishdan keyin rasm saqlash muddatining
# shuncha barobari o'tsa, rasmlari ham o'chiriladi (docs/06: shaxsiy ma'lumot muddatsiz saqlanmaydi).
STALE_INQUIRY_MULTIPLIER = 3


@shared_task
def purge_expired_photos():
    """Texpasport, qism, qaytarish rasmlari va to'lov cheklarini o'chiradi (docs/06: rasmlar muddat o'tgach avtomatik o'chiriladi):
    - so'rov/buyurtma yopilgandan keyin `BusinessSettings.photo_retention_days` kun o'tgach;
    - yopilmagan, lekin harakatsiz qolgan so'rovlar (yangi, ko'rib chiqilmoqda, aniqlik kerak, narx
      yuborilgan) — oxirgi o'zgarishdan `photo_retention_days × STALE_INQUIRY_MULTIPLIER` kun o'tgach."""
    from apps.core.models import BusinessSettings
    from apps.inquiries.models import Inquiry
    from apps.orders.models import Order, PaymentClaim, ReturnRequest

    days = BusinessSettings.get().photo_retention_days
    cutoff = timezone.now() - dt.timedelta(days=days)
    stale_cutoff = timezone.now() - dt.timedelta(days=days * STALE_INQUIRY_MULTIPLIER)
    purged = 0

    # So'rov yopilgan va unga bog'liq buyurtmalar ham yopilgan bo'lishi kerak
    active_orders = Order.objects.filter(
        Q(closed_at__isnull=True) | Q(closed_at__gt=cutoff), inquiry_id__isnull=False
    ).values_list("inquiry_id", flat=True)
    closed = Q(closed_at__isnull=False, closed_at__lte=cutoff)
    stale = Q(closed_at__isnull=True, status__in=Inquiry.OPEN_STATUSES, updated_at__lte=stale_cutoff)
    inquiries = Inquiry.objects.filter(closed | stale, photos_purged_at__isnull=True).exclude(pk__in=active_orders)
    for inquiry in inquiries:
        if _delete_file(inquiry.registration_photo):
            inquiry.registration_photo = ""
            purged += 1
        for item in inquiry.items.all():
            if _delete_file(item.photo):
                item.photo = ""
                item.save(update_fields=["photo"])
                purged += 1
        # updated_at o'zgarmasin (save() auto_now uni yangilardi) — update() bilan yozamiz
        Inquiry.objects.filter(pk=inquiry.pk).update(registration_photo="", photos_purged_at=timezone.now())

    returns = ReturnRequest.objects.filter(
        photos_purged_at__isnull=True, order_item__order__closed_at__lte=cutoff
    ).filter(Q(status=ReturnRequest.Status.REJECTED) | Q(status=ReturnRequest.Status.REFUNDED))
    for ret in returns:
        if _delete_file(ret.photo):
            purged += 1
        ret.photo = ""
        ret.photos_purged_at = timezone.now()
        ret.save(update_fields=["photo", "photos_purged_at"])

    # QR to'lov cheklari (shaxsiy ma'lumot): buyurtma yopilgandan keyin shu muddat o'tgach
    claims = PaymentClaim.objects.filter(
        receipt_purged_at__isnull=True, order__closed_at__isnull=False, order__closed_at__lte=cutoff
    )
    for claim in claims:
        if _delete_file(claim.receipt):
            purged += 1
        PaymentClaim.objects.filter(pk=claim.pk).update(receipt="", receipt_purged_at=timezone.now())
    logger.info("O'chirilgan rasmlar: %s", purged)
    return purged


@shared_task
def seed_next_year_holidays():
    """Keyingi yilning sanasi o'zgarmas bayramlarini qo'shadi (har yili dekabrda, Celery beat).
    Hayitlar va ko'chirilgan dam olish kunlari har yili e'lon qilinadi — admin panelda qo'lda qo'shiladi."""
    from django.core.management import call_command

    year = timezone.localdate().year + 1
    call_command("seed_reference", "--only", "holidays", "--year", str(year), verbosity=0)
    logger.warning(
        "%s-yil bayramlari qo'shildi. Ramazon va Qurbon hayit sanalarini admin panelda qo'lda qo'shing.", year
    )
    return year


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


@shared_task
def send_reminders():
    """Har 10 daqiqada: javobsiz qolgan ishlar bo'yicha menejer va mijozlarga eslatma (reminders.py)."""
    from . import reminders

    return reminders.send_due_reminders()


@shared_task(bind=True, autoretry_for=(telegram.TelegramError,), retry_backoff=30, max_retries=5)
def send_telegram_photo(self, chat_id, file_id, caption=""):
    """Botga kelgan rasmni (file_id bo'yicha) xodimga uzatadi — fayl serverga yuklab olinmaydi."""
    return bool(telegram.send_photo(chat_id, file_id, caption).get("ok"))
