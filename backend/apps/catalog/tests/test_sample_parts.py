"""Namunaviy qismlar va barcha qism rasmlaridagi sayt logosi."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.urls import reverse
from PIL import Image, ImageChops

from apps.catalog import images
from apps.catalog.models import Part, PartImage
from apps.catalog.sample_parts import SAMPLES

from .test_images import add_image, dark_box, make_bytes, open_file, part  # noqa: F401

pytestmark = pytest.mark.django_db


@pytest.fixture
def seeded(db):
    call_command("seed_reference", verbosity=0)
    call_command("seed_categories", verbosity=0)
    call_command("seed_sample_parts", verbosity=0)


def test_ten_complete_sample_parts(client, seeded):
    parts = list(Part.objects.prefetch_related("images", "fitments"))
    assert len(parts) == len(SAMPLES) == 10
    for item in parts:
        assert item.show_in_catalog and item.category and item.vehicle_type and item.main_image.is_processed
        assert item.approx_price is None  # tasdiqlanmagan narx yozilmaydi
        for lang in ("uz", "uz_cyrl", "ru", "en"):
            assert getattr(item, f"name_{lang}") and getattr(item, f"description_{lang}")
        assert client.get(item.get_absolute_url()).status_code == 200
    assert sum(p.fitments.count() for p in parts) == 9  # ma'lumotnomada hamma model topildi
    bmw = Part.objects.get(brand__name="BMW")
    assert [a.brand.name for a in bmw.analogs()] == ["Mann-Filter"]
    assert client.get(reverse("catalog:list") + "?category=brakes").status_code == 200


def test_seed_again_keeps_manager_edits(seeded):
    item = Part.objects.get(number_clean="26300-35505".replace("-", ""))
    item.name_uz, item.approx_price, item.show_in_catalog = "Menejer nomi", 90_000, False
    item.save()
    call_command("seed_sample_parts", verbosity=0)
    item.refresh_from_db()
    assert (item.name_uz, item.approx_price, item.show_in_catalog) == ("Menejer nomi", 90_000, False)
    assert Part.objects.count() == 10 and PartImage.objects.count() == 10


def test_seed_needs_categories(db):
    with pytest.raises(CommandError):
        call_command("seed_sample_parts")


def _logo_box(size):
    pad, logo = round(min(size) * images.PADDING), images.watermark(size[0])
    return (size[0] - pad - logo.width, size[1] - pad - logo.height, size[0] - pad, size[1] - pad)


@pytest.mark.parametrize("name", list(images.RENDITIONS))
@pytest.mark.parametrize("shape", [(1200, 900), (500, 1500), (1500, 500)])
def test_logo_on_every_rendition_same_place_never_covers_part(part, name, shape):  # noqa: F811
    size = images.RENDITIONS[name]
    image = add_image(part, make_bytes(size=shape, draw=dark_box((40, 40, shape[0] - 40, shape[1] - 40), (200, 30, 30))))
    out = open_file(image.renditions[name]["jpg"]).convert("RGB")
    assert out.size == size
    box = _logo_box(size)
    # Kutilgan ko'rinish: toza plitka + logo. Farq faqat JPEG shovqini bo'lishi mumkin — qism logo joyiga tushmagan
    expected = Image.new("RGB", size, images.TILE_COLOR)
    logo = images.watermark(size[0])
    expected.paste(logo, box[:2], logo)
    diff = ImageChops.difference(out.crop(box), expected.crop(box)).convert("L")
    assert sum(i * n for i, n in enumerate(diff.histogram())) / (diff.width * diff.height) < 6
    dark = out.crop(box).convert("L").point(lambda v: 255 if v < 90 else 0).histogram()[255]
    assert dark / (logo.width * logo.height) > 0.05  # logo haqiqatan chizilgan


def test_photo_with_real_background_gets_logo_too(part):  # noqa: F811
    def draw(d, im):
        for x in range(0, im.width, 8):
            d.line([(x, 0), (x, im.height)], fill=((x * 7) % 255, (x * 3) % 255, 90), width=8)

    image = add_image(part, make_bytes(draw=draw))
    out = open_file(image.renditions["card"]["jpg"]).convert("RGB")
    corner = out.crop(_logo_box((640, 480)))
    assert corner.getpixel((corner.width // 5, 2))[2] > 230  # logo och plitka ustida, rang-barang fonda emas


def test_rebuild_missing_updates_photos_without_logo(part, django_capture_on_commit_callbacks):  # noqa: F811
    image = add_image(part)
    old = {k: {**v, "jpg": v["jpg"].replace(f"-v{images.PIPELINE_VERSION}-", "-v1-"),
               "webp": v["webp"].replace(f"-v{images.PIPELINE_VERSION}-", "-v1-")} for k, v in image.renditions.items()}
    PartImage.objects.filter(pk=image.pk).update(renditions=old)
    with django_capture_on_commit_callbacks(execute=True):
        call_command("rebuild_part_images", "--missing", verbosity=0)
    image.refresh_from_db()
    assert f"-v{images.PIPELINE_VERSION}-" in image.renditions["card"]["jpg"]


def test_part_form_short_and_cyrillic_filled(client, django_user_model):
    """Menejerlar yo'riqnomasidagi yo'l: faqat asosiy maydonlar, qolgani o'zi to'ladi."""
    from apps.catalog.models import Brand, Category

    client.force_login(django_user_model.objects.create_superuser("ega-test", password="x"))
    brand, category = Brand.objects.create(name="NGK"), Category.objects.create(name="Svechalar", slug="t-svecha")
    url = reverse("admin:catalog_part_add")
    html = client.get(url).content.decode()
    assert html.index('name="upload_images"') < html.index('name="description_uz"') < html.index('name="name_en"')
    data = {"brand": brand.pk, "number": "BKR6E", "name_uz": "Moy filtri", "category": category.pk,
            "show_in_catalog": "on"}
    for prefix in ("images", "fitments", "cross_as_part"):
        data |= {f"{prefix}-TOTAL_FORMS": 0, f"{prefix}-INITIAL_FORMS": 0}
    data["upload_images"] = [SimpleUploadedFile("a.jpg", make_bytes(), content_type="image/jpeg")]
    response = client.post(url, data)
    assert response.status_code == 302, response.context["adminform"].form.errors
    item = Part.objects.get(number="BKR6E")
    assert item.name_uz_cyrl == "Мой фильтри" and item.main_image.is_processed
