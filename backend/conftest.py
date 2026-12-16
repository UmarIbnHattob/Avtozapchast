import pytest
from django.core.cache import cache


def _private_file_fields():
    """`storage=private_storage` (chaqiriladigan) maydonlar: Django uni model yuklanganda BIR MARTA chaqiradi,
    shuning uchun `settings.STORAGES` ni almashtirish ularga ta'sir qilmaydi — test ichida qayta bog'lanadi."""
    from django.apps import apps

    from apps.core.utils import private_storage

    return [
        field
        for model in apps.get_models()
        for field in model._meta.concrete_fields
        if getattr(field, "_storage_callable", None) is private_storage
    ]


@pytest.fixture(autouse=True)
def _test_settings(settings, tmp_path, monkeypatch):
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
    # Shaxsiy fayllar (chek, texpasport, qaytarish rasmi) haqiqiy backend/private_media/ ga yozilmasin
    from django.core.files.storage import storages

    for field in _private_file_fields():
        monkeypatch.setattr(field, "storage", storages["private"])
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


def add_quote(item, sale_price, kind="original", brand="Toyota", number="48510-60320", valid_days=7,
              shipping_price=0, shipping_cost=0, shipping_method="air", lead_time=(5, 21)):
    """Variant: qism narxi (1 dona) va chet eldan olib kelish narxi (butun qator) alohida."""
    from apps.inquiries.models import Quote

    return Quote.objects.create(
        item=item,
        kind=kind,
        brand_name=brand,
        part_number=number,
        cost=100,
        currency="USD",
        rate=12500,
        markup_percent=20,
        sale_price=sale_price,
        shipping_method=shipping_method,
        shipping_price=shipping_price,
        shipping_cost=shipping_cost,
        lead_time_min=lead_time[0],
        lead_time_max=lead_time[1],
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


# --- Ommaviy sayt testlari uchun fixture'lar ---------------------------------------------


def make_png(name="photo.png", size=(4, 4)):
    """Kichik haqiqiy PNG fayl (Pillow bilan yaratiladi)."""
    import io

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", size, (200, 30, 30)).save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


@pytest.fixture
def catalog_part(db, make_model):
    """Katalogda ko'rinadigan qism, Toyota Land Cruiser 200 ga mos (2010–2020)."""
    from apps.catalog.models import Brand, Part, PartFitment

    make, model = make_model
    brand = Brand.objects.create(name="Toyota", is_original=True)
    part = Part.objects.create(
        brand=brand, number="04465-60320", name="Old tormoz kolodkasi", show_in_catalog=True, approx_price=1_200_000
    )
    PartFitment.objects.create(part=part, make=make, model=model, year_from=2010, year_to=2020)
    return part


@pytest.fixture
def other_part(db):
    """Katalogdagi, boshqa markaga mos qism."""
    from apps.catalog.models import Brand, Part, PartFitment
    from apps.vehicles.models import Make

    brand = Brand.objects.create(name="Bosch")
    part = Part.objects.create(brand=brand, number="0986494123", name="Brake pads Bosch", show_in_catalog=True)
    PartFitment.objects.create(part=part, make=Make.objects.create(name="Hyundai"))
    return part
