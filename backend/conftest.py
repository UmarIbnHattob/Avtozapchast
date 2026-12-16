import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def _test_settings(settings, tmp_path):
    """Testlarda: tashqi xizmatlarga murojaat yo'q, fayllar vaqtinchalik papkada."""
    settings.CELERY_TASK_ALWAYS_EAGER = True
    settings.TELEGRAM_BOT_TOKEN = ""
    settings.SMS_BACKEND = "console"
    settings.MEDIA_ROOT = str(tmp_path / "media")
    settings.STORAGES = {
        **settings.STORAGES,
        "private": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
            "OPTIONS": {"location": str(tmp_path / "private"), "base_url": None},
        },
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    settings.SECURE_SSL_REDIRECT = False
    settings.ALLOWED_HOSTS = ["testserver", "autozapchast.uz"]
    cache.clear()
    yield
    cache.clear()


# --- Umumiy fixture'lar ----------------------------------------------------------------

import datetime as dt  # noqa: E402

from django.utils import timezone  # noqa: E402


@pytest.fixture
def manager_user(django_user_model):
    return django_user_model.objects.create_user(
        username="menejer", password="Parol-12345", role="manager", is_staff=True, telegram_id=111
    )


@pytest.fixture
def admin_user_obj(django_user_model):
    return django_user_model.objects.create_superuser(username="admin", password="Parol-12345", role="admin")


@pytest.fixture
def region(db):
    from apps.core.models import Region

    return Region.objects.order_by("sort_order").first()


@pytest.fixture
def customer(db, region):
    from apps.customers.models import Customer

    return Customer.objects.create(phone="+998901234567", name="Alisher", region=region)


@pytest.fixture
def make_model(db):
    from apps.vehicles.models import Make, VehicleModel, VehicleType

    car = VehicleType.objects.get(code="car")
    make = Make.objects.create(name="Toyota")
    make.vehicle_types.add(car)
    model = VehicleModel.objects.create(make=make, name="Land Cruiser 200", vehicle_type=car)
    return make, model


@pytest.fixture
def usd_rate(db):
    from apps.suppliers.models import CurrencyRate

    return CurrencyRate.objects.create(date=timezone.localdate(), currency="USD", rate="12500")


@pytest.fixture
def inquiry(db, customer, make_model):
    from apps.inquiries.services import create_inquiry

    make, model = make_model
    return create_inquiry(
        customer,
        [
            {"name": "Old amortizator", "part_number": "48510-60320", "quantity": 2},
            {"name": "Moy filtri", "quantity": 1},
        ],
        channel="site",
        notify=False,
        vin="JTMHV05J604123456",
        make=make,
        model=model,
        year=2015,
    )


def add_quote(item, sale_price, kind="original", brand="Toyota", number="48510-60320", valid_days=7):
    from apps.inquiries.models import Quote

    return Quote.objects.create(
        item=item,
        kind=kind,
        brand_name=brand,
        part_number=number,
        cost=100,
        currency="USD",
        rate=12500,
        delivery_cost=50_000,
        markup_percent=20,
        sale_price=sale_price,
        lead_time_min=5,
        lead_time_max=21,
        valid_until=timezone.localdate() + dt.timedelta(days=valid_days),
    )


@pytest.fixture
def quoted_inquiry(inquiry):
    from apps.inquiries.models import Inquiry

    items = list(inquiry.items.all())
    add_quote(items[0], 5_000_000)
    add_quote(items[0], 3_000_000, kind="analog", brand="KYB", number="339101")
    add_quote(items[1], 200_000, brand="Toyota", number="04152-YZZA1")
    inquiry.set_status(Inquiry.Status.QUOTED)
    return inquiry
