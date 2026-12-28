"""Avtomatik eslatmalar: kimga, qachon va necha marta."""

import datetime as dt

import pytest
from django.contrib import admin
from django.utils import timezone

from apps.core.models import BusinessSettings
from apps.inquiries.models import Inquiry
from apps.notifications import reminders
from apps.notifications import services as notify
from apps.notifications.models import ReminderLog
from apps.orders.models import Order, PaymentClaim

pytestmark = pytest.mark.django_db

H, M = dt.timedelta(hours=1), dt.timedelta(minutes=1)
NOON = timezone.make_aware(dt.datetime(2026, 12, 15, 12, 0))


@pytest.fixture
def out(monkeypatch):
    messages = []
    monkeypatch.setattr(notify, "_enqueue_telegram", lambda chat, text, buttons=None: messages.append((chat, text, buttons)))
    return messages


def _set(obj, **values):
    type(obj).objects.filter(pk=obj.pk).update(**values)
    obj.refresh_from_db()


def _settings(**values):
    biz = BusinessSettings.objects.get(pk=1)
    for name, value in values.items():
        setattr(biz, name, value)
    biz.save()


def test_new_inquiry_reminded_after_delay_and_repeated_at_most_three_times(inquiry, manager_user, out):
    _set(inquiry, created_at=NOON - 20 * M)
    assert reminders.send_due_reminders(NOON) == 0
    assert reminders.send_due_reminders(NOON + 15 * M) == 1
    chat, text, buttons = out[0]
    assert chat == 111 and inquiry.number in text
    assert buttons[0][0]["url"].endswith(inquiry.get_manager_url())
    # Takror oralig'i kelmaguncha jim
    assert reminders.send_due_reminders(NOON + 25 * M) == 0
    assert reminders.send_due_reminders(NOON + 4 * H) == 1
    assert reminders.send_due_reminders(NOON + 7 * H + 30 * M) == 1
    # Uch martadan keyin umuman yuborilmaydi
    assert reminders.send_due_reminders(NOON + 24 * H) == 0
    assert ReminderLog.objects.get().count == 3 and len(out) == 3


def test_quiet_hours_and_switch(inquiry, manager_user, out):
    night = NOON.replace(hour=23)
    _set(inquiry, created_at=night - 5 * H)
    assert reminders.send_due_reminders(night) == 0
    _settings(reminders_enabled=False)
    assert reminders.send_due_reminders(NOON + 24 * H) == 0
    _settings(reminders_enabled=True, reminder_new_minutes=0)
    assert reminders.send_due_reminders(NOON + 24 * H) == 0
    assert out == []


def test_repeat_zero_reminds_once(inquiry, manager_user, out):
    _settings(reminder_repeat_hours=0)
    _set(inquiry, created_at=NOON - H)
    assert reminders.send_due_reminders(NOON) == 1
    assert reminders.send_due_reminders(NOON + 6 * H) == 0


def test_assigned_request_goes_only_to_its_manager(inquiry, manager_user, django_user_model, out):
    second = django_user_model.objects.create_user("ikkinchi", password="x", is_staff=True, telegram_id=222)
    _set(inquiry, status=Inquiry.Status.IN_REVIEW, manager=second, updated_at=NOON - 5 * H)
    assert reminders.send_due_reminders(NOON) == 1
    assert [m[0] for m in out] == [222]
    # Biriktirilgan xodim xabar ola olmasa — hammaga
    second.is_active = False
    second.save()
    assert reminders.send_due_reminders(NOON + 4 * H) == 1
    assert out[-1][0] == 111


def test_order_and_payment_in_one_message(customer, manager_user, out):
    order = Order.objects.create(customer=customer, status=Order.Status.AWAITING_CONFIRMATION,
                                 goods_total=500_000, total=500_000)
    paying = Order.objects.create(customer=customer, status=Order.Status.AWAITING_ADVANCE,
                                  goods_total=900_000, total=900_000)
    claim = PaymentClaim.objects.create(order=paying, amount=270_000)
    Order.objects.update(created_at=NOON - H)
    PaymentClaim.objects.filter(pk=claim.pk).update(created_at=NOON - H)
    assert reminders.send_due_reminders(NOON) == 2
    assert len(out) == 1
    assert order.number in out[0][1] and paying.number in out[0][1] and "270 000" in out[0][1].replace("\xa0", " ")


def _quoted(quoted_inquiry, days_ago, valid_days, telegram_id=555):
    if telegram_id:
        quoted_inquiry.customer.telegram_id = telegram_id
        quoted_inquiry.customer.save()
    _set(quoted_inquiry, status=Inquiry.Status.QUOTED, quoted_at=NOON - dt.timedelta(days=days_ago))
    for item in quoted_inquiry.items.all():
        item.quotes.update(valid_until=NOON.date() + dt.timedelta(days=valid_days))


def test_customer_followup_once(quoted_inquiry, manager_user, out):
    _quoted(quoted_inquiry, days_ago=1, valid_days=5)
    assert reminders.send_due_reminders(NOON) == 0
    assert reminders.send_due_reminders(NOON + 24 * H) == 1
    assert out[0][0] == 555 and quoted_inquiry.number in out[0][1]
    assert reminders.send_due_reminders(NOON + 48 * H) == 0
    # Muddat tugashidan bir kun oldin — oxirgi xabar
    assert reminders.send_due_reminders(NOON + 96 * H) == 1
    assert len(out) == 2 and "20.12.2026" in out[1][1]
    assert reminders.send_due_reminders(NOON + 120 * H) == 0


def test_followup_and_expiry_together_are_one_message(quoted_inquiry, out):
    _quoted(quoted_inquiry, days_ago=3, valid_days=1)
    assert reminders.send_due_reminders(NOON) == 1
    assert reminders.send_due_reminders(NOON + H) == 0
    assert len(out) == 1


def test_new_prices_start_the_count_again(quoted_inquiry, out):
    _quoted(quoted_inquiry, days_ago=3, valid_days=10)
    assert reminders.send_due_reminders(NOON) == 1
    _set(quoted_inquiry, quoted_at=NOON + H)
    assert reminders.send_due_reminders(NOON + 72 * H) == 1


def test_expired_or_answered_prices_are_not_reminded(quoted_inquiry, out):
    _quoted(quoted_inquiry, days_ago=5, valid_days=-1)
    assert reminders.send_due_reminders(NOON) == 0
    _quoted(quoted_inquiry, days_ago=5, valid_days=3)
    _set(quoted_inquiry, status=Inquiry.Status.ACCEPTED)
    assert reminders.send_due_reminders(NOON) == 0


def test_customer_without_telegram_is_in_managers_call_list(quoted_inquiry, manager_user, out, settings):
    settings.SMS_BACKEND = ""
    _quoted(quoted_inquiry, days_ago=3, valid_days=5, telegram_id=None)
    assert reminders.send_due_reminders(NOON) == 1
    assert out[0][0] == 111 and quoted_inquiry.customer.phone in out[0][1]
    assert reminders.send_due_reminders(NOON + 4 * H) == 0


def test_long_list_is_shortened(customer, manager_user, out):
    for _i in range(12):
        Inquiry.objects.create(customer=customer)
    Inquiry.objects.update(created_at=NOON - H)
    assert reminders.send_due_reminders(NOON) == 12
    assert out[0][1].count("•") == reminders.LINES_PER_KIND
    assert sum(len(row) for row in out[0][2]) == reminders.BUTTONS_MAX


def test_log_is_read_only_in_admin(rf, owner_user=None):
    model_admin = admin.site._registry[ReminderLog]
    assert not model_admin.has_add_permission(rf.get("/")) and not model_admin.has_change_permission(rf.get("/"))
    assert str(ReminderLog(kind="review", object_id=5, count=2))


def test_beat_schedule_has_reminders(settings):
    from apps.notifications import tasks

    assert settings.CELERY_BEAT_SCHEDULE["send-reminders"]["task"] == tasks.send_reminders.name
