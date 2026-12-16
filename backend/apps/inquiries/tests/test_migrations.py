"""Olib kelish narxini ajratish migratsiyasi (inquiries 0003): eski delivery_cost → shipping_cost."""

import datetime as dt

import pytest
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from apps.orders.tests.test_idempotency import _reseed

OLD = [("inquiries", "0002_inquiry_notify_chat_id"), ("orders", "0003_return_commission_base")]
NEW = [("inquiries", "0003_shipping_separate")]


@pytest.fixture
def migrating_db(django_db_setup, django_db_blocker):
    """Migratsiyalar tranzaksiyadan tashqarida bajariladi — oxirida baza to'liq holatga qaytariladi."""
    from django.core.cache import cache

    with django_db_blocker.unblock():
        try:
            yield
        finally:
            call_command("migrate", verbosity=0)
            call_command("flush", interactive=False, verbosity=0)
            _reseed()
            cache.clear()


def test_migration_moves_delivery_cost_to_shipping_cost(migrating_db):
    """Eski delivery_cost (1 dona) → shipping_cost (butun qator); mijoz summasi o'zgarmaydi (shipping_price = 0),
    sale_price tarixiy qiymatda qoladi."""
    executor = MigrationExecutor(connection)
    executor.migrate(OLD)
    apps = executor.loader.project_state(OLD).apps
    Customer = apps.get_model("customers", "Customer")
    Inquiry = apps.get_model("inquiries", "Inquiry")
    Item = apps.get_model("inquiries", "InquiryItem")
    Quote = apps.get_model("inquiries", "Quote")
    customer = Customer.objects.create(phone="+998901112233", name="Test")
    inquiry = Inquiry.objects.create(customer=customer, number="Z-TEST-1", token="tok-migration-test")
    item = Item.objects.create(inquiry=inquiry, name="Amortizator", quantity=3)
    common = {"item": item, "cost": 100, "currency": "USD", "rate": 12500, "markup_percent": 20,
              "lead_time_min": 5, "lead_time_max": 21, "valid_until": dt.date(2030, 1, 1)}
    with_delivery = Quote.objects.create(delivery_cost=50_000, sale_price=1_560_000, **common)
    without_delivery = Quote.objects.create(delivery_cost=0, sale_price=1_500_000, **common)

    executor = MigrationExecutor(connection)
    executor.migrate(NEW)
    apps = executor.loader.project_state(NEW).apps
    Quote = apps.get_model("inquiries", "Quote")
    migrated = Quote.objects.get(pk=with_delivery.pk)
    assert migrated.shipping_cost == 150_000  # 50 000 × 3
    assert migrated.shipping_price == 0  # eski sale_price ichida yetkazish bor — mijozdan ikki marta olinmaydi
    assert migrated.sale_price == 1_560_000
    assert migrated.shipping_method == ""
    untouched = Quote.objects.get(pk=without_delivery.pk)
    assert (untouched.shipping_cost, untouched.shipping_price, untouched.sale_price) == (0, 0, 1_500_000)

    # Orqaga: shipping_cost // soni → delivery_cost
    executor = MigrationExecutor(connection)
    executor.migrate(OLD)
    apps = executor.loader.project_state(OLD).apps
    assert apps.get_model("inquiries", "Quote").objects.get(pk=with_delivery.pk).delivery_cost == 50_000
