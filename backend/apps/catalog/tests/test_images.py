"""Qism rasmlari: tekshirish, EXIF, shaffoflik, chetni kesish, o'lchamlar, fayllarni tozalash, asosiy rasm."""

import io

import pytest
from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.template import Context, Template
from PIL import Image, ImageDraw

from apps.catalog import images as pipeline
from apps.catalog.models import Brand, Category, Part, PartImage

pytestmark = pytest.mark.django_db

TILE = pipeline.TILE_COLOR


def make_bytes(size=(1200, 900), bg=(255, 255, 255), fmt="JPEG", mode="RGB", draw=None, exif=None, **save):
    im = Image.new(mode, size, bg)
    if draw:
        draw(ImageDraw.Draw(im), im)
    buf = io.BytesIO()
    if exif is not None:
        save["exif"] = exif.tobytes()
    im.save(buf, fmt, **save)
    return buf.getvalue()


def upload(data, name="photo.jpg"):
    return SimpleUploadedFile(name, data, content_type="image/jpeg")


def dark_box(box, color=(40, 40, 50)):
    return lambda d, im: d.rectangle(box, fill=color)


def non_tile_bbox(im: Image.Image, tolerance=12):
    """Plitka rangidan farq qiladigan piksellar chegarasi (obyekt qayerda)."""
    diff = pipeline._max_channel_diff(im.convert("RGB"), TILE)
    return diff.point(lambda v: 255 if v > tolerance else 0).getbbox()


def above_logo(im: Image.Image) -> Image.Image:
    """Rasmning qism joylashadigan qismi — pastdagi sayt logosi maydonisiz."""
    pad = round(min(im.size) * pipeline.PADDING)
    return im.crop((0, 0, im.width, im.height - pad - pipeline.watermark(im.width).height))


def open_file(name):
    with default_storage.open(name, "rb") as fh:
        data = fh.read()
    im = Image.open(io.BytesIO(data))
    im.load()
    return im


@pytest.fixture
def part(db):
    brand = Brand.objects.create(name="Bosch")
    return Part.objects.create(brand=brand, number="0986494123", name="Brake pads", show_in_catalog=True)


def add_image(part, data=None, **kwargs):
    data = data or make_bytes(draw=dark_box((300, 200, 900, 700)))
    with transaction.atomic():
        return PartImage.objects.create(part=part, image=upload(data), **kwargs)


# --- Tekshirish -------------------------------------------------------------------------------------


def test_rejects_non_image_and_wrong_format():
    with pytest.raises(ValidationError) as exc:
        pipeline.validate_part_image(upload(b"definitely not an image"))
    assert exc.value.code == "image_invalid"
    gif = make_bytes(fmt="GIF", mode="P", bg=0)
    with pytest.raises(ValidationError) as exc:
        pipeline.validate_part_image(SimpleUploadedFile("a.gif", gif, content_type="image/gif"))
    assert exc.value.code == "image_format"


def test_rejects_truncated_file():
    data = make_bytes(size=(1200, 900), draw=dark_box((10, 10, 1100, 800)), quality=95)
    with pytest.raises(ValidationError):
        pipeline.validate_part_image(upload(data[: len(data) // 2]))


def test_rejects_tiny_image_with_clear_message():
    with pytest.raises(ValidationError) as exc:
        pipeline.validate_part_image(upload(make_bytes(size=(390, 300))))
    assert exc.value.code == "image_small"
    assert "390×300" in exc.value.messages[0] and "400" in exc.value.messages[0]
    # Uzun tomoni 400 — yetarli
    pipeline.validate_part_image(upload(make_bytes(size=(400, 120))))


def test_rejects_too_large_file(settings):
    settings.UPLOAD_MAX_IMAGE_MB = 0
    with pytest.raises(ValidationError):
        pipeline.validate_part_image(upload(make_bytes()))


def test_model_full_clean_runs_validator(part):
    image = PartImage(part=part, image=upload(make_bytes(size=(200, 150))))
    with pytest.raises(ValidationError) as exc:
        image.full_clean()
    assert "image" in exc.value.message_dict


# --- Ishlov berish --------------------------------------------------------------------------------------


def test_renditions_have_exact_sizes_and_formats(part):
    image = add_image(part)
    assert image.is_processed and image.content_hash
    for key, (width, height) in pipeline.RENDITIONS.items():
        entry = image.renditions[key]
        assert (entry["w"], entry["h"]) == (width, height)
        webp, jpg = open_file(entry["webp"]), open_file(entry["jpg"])
        assert webp.format == "WEBP" and jpg.format == "JPEG"
        assert webp.size == jpg.size == (width, height)
        assert f"-{image.content_hash}-v{pipeline.PIPELINE_VERSION}-{key}." in entry["jpg"]
        assert entry["jpg"].startswith(f"parts/{part.pk}/{image.pk}-")
    master = open_file(image.image.name)
    assert image.image.name == f"parts/{part.pk}/{image.pk}-{image.content_hash}.jpg"
    assert (image.width, image.height) == master.size == (1200, 900)


def test_object_is_centred_padded_and_not_cropped(part):
    # Keng obyekt va uning o'ng chetidagi ingichka och-kulrang chiziq (kesilib ketmasligi kerak)
    def draw(d, im):
        d.rectangle((100, 300, 1000, 600), fill=(30, 30, 30))
        d.rectangle((1000, 440, 1150, 444), fill=(200, 200, 200))

    image = add_image(part, make_bytes(size=(1200, 900), draw=draw))
    card = open_file(image.renditions["card"]["jpg"])
    area = above_logo(card)
    left, top, right, bottom = non_tile_bbox(area)
    pad = round(480 * pipeline.PADDING)
    # Butun obyekt (chiziq bilan) ko'rinadi va chetga tegmaydi
    assert left >= pad - 2 and right <= 640 - pad + 2
    # Nisbat saqlangan: (1150-100) / (600-300) = 3.5
    assert abs((right - left) / (bottom - top) - 3.5) < 0.25
    # Markazda
    assert abs((left + right) / 2 - 320) <= 3 and abs((top + bottom) / 2 - (pad + area.height - pad // 2) / 2) <= 3
    # Fon — plitka rangi
    assert all(abs(a - b) <= 3 for a, b in zip(card.convert("RGB").getpixel((3, 3)), TILE))


def test_white_background_replaced_but_inner_white_kept(part):
    def draw(d, im):
        d.ellipse((200, 100, 1000, 800), fill=(50, 50, 60))
        d.ellipse((520, 370, 680, 530), fill=(255, 255, 255))  # obyekt ichidagi oq teshik

    image = add_image(part, make_bytes(draw=draw))
    card = open_file(image.renditions["card"]["jpg"]).convert("RGB")
    corner, centre = card.getpixel((4, 4)), card.getpixel((320, 240))
    assert all(abs(a - b) <= 3 for a, b in zip(corner, TILE))
    assert min(centre) >= 245 and abs(centre[0] - centre[2]) <= 4  # oq, ko'kimtir plitka emas


def test_photo_background_is_not_trimmed(part):
    # Bir xil bo'lmagan fon (gradient) — haqiqiy fotosurat: kesilmaydi, butun kadr ko'rinadi
    def draw(d, im):
        for x in range(im.width):
            d.line((x, 0, x, im.height), fill=(x * 255 // im.width, 120, 255 - x * 255 // im.width))

    image = add_image(part, make_bytes(size=(1200, 600), draw=draw))
    card = open_file(image.renditions["card"]["jpg"])
    left, top, right, bottom = non_tile_bbox(above_logo(card))
    assert abs((right - left) / (bottom - top) - 2.0) < 0.05


def test_exif_rotation_applied_and_metadata_stripped(part):
    exif = Image.Exif()
    exif[0x0112] = 6  # 90° soat yo'nalishida
    exif[0x010F] = "SecretCam"
    exif[0x8825] = {1: "N", 2: (41.0, 18.0, 0.0), 3: "E", 4: (69.0, 16.0, 0.0)}  # GPS
    data = make_bytes(size=(1200, 600), draw=dark_box((0, 0, 300, 600), (200, 0, 0)), exif=exif)
    assert Image.open(io.BytesIO(data)).getexif().get(0x0112) == 6
    image = add_image(part, data)
    master = open_file(image.image.name)
    assert master.size == (600, 1200)  # portret
    assert (image.width, image.height) == (600, 1200)
    # Qizil blok chapda edi → aylantirilgandan keyin tepada
    assert master.convert("RGB").getpixel((300, 50))[0] > 150
    for name in [image.image.name, *pipeline.rendition_files(image.renditions)]:
        im = open_file(name)
        assert not im.getexif(), name
        assert "exif" not in im.info and "icc_profile" not in im.info
        with default_storage.open(name, "rb") as fh:
            assert b"SecretCam" not in fh.read()


def test_transparent_png_composited_on_tile(part):
    def draw(d, im):
        d.rectangle((300, 200, 900, 700), fill=(220, 0, 0, 255))

    data = make_bytes(size=(1200, 900), bg=(0, 0, 0, 0), fmt="PNG", mode="RGBA", draw=draw)
    image = add_image(part, data)
    assert image.image.name.endswith(".png")  # shaffoflik masterda saqlanadi
    for key in ("thumb", "card"):
        out = open_file(image.renditions[key]["jpg"]).convert("RGB")
        w, h = out.size
        assert all(abs(a - b) <= 3 for a, b in zip(out.getpixel((2, 2)), TILE))
        r, g, b = out.getpixel((w // 2, h // 2))
        assert r > 180 and g < 60 and b < 60
        assert out.getpixel((2, 2)) != (0, 0, 0)  # qora fon chiqmagan


def test_replacing_image_deletes_old_files(part, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        image = add_image(part)
    old_files = image.stored_files()
    assert old_files and all(default_storage.exists(n) for n in old_files)
    # Admin kabi: bazadan o'qilgan obyektga yangi fayl
    image = PartImage.objects.get(pk=image.pk)
    image.image = upload(make_bytes(draw=dark_box((100, 100, 500, 800))), "new.png")
    with django_capture_on_commit_callbacks(execute=True):
        image.save()
    new_files = image.stored_files()
    assert new_files.isdisjoint(old_files)
    assert all(default_storage.exists(n) for n in new_files)
    assert not any(default_storage.exists(n) for n in old_files)
    # Yuklangan xom fayl ham qolmaydi
    assert sorted(n for n in default_storage.listdir(f"parts/{part.pk}")[1] if n.startswith("upload-")) == []


def test_deleting_image_and_part_removes_files(part, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        first = add_image(part)
        second = add_image(part)
    files = first.stored_files() | second.stored_files()
    with django_capture_on_commit_callbacks(execute=True):
        first.delete()
    assert not any(default_storage.exists(n) for n in first.stored_files())
    assert all(default_storage.exists(n) for n in second.stored_files())
    with django_capture_on_commit_callbacks(execute=True):
        part.delete()
    assert not any(default_storage.exists(n) for n in files)


def test_rebuild_command_processes_legacy_images(part, django_capture_on_commit_callbacks):
    # Eski usulda saqlangan (ishlov berilmagan) rasm — EXIF bilan
    exif = Image.Exif()
    exif[0x010F] = "OldCam"
    name = default_storage.save(f"parts/{part.pk}/legacy.jpg", io.BytesIO(make_bytes(exif=exif)))
    PartImage.objects.bulk_create([PartImage(part=part, image=name, is_primary=True)])
    legacy = PartImage.objects.get(part=part)
    assert not legacy.is_processed
    out = io.StringIO()
    with django_capture_on_commit_callbacks(execute=True):
        call_command("rebuild_part_images", "--missing", stdout=out)
    legacy.refresh_from_db()
    assert legacy.is_processed and "1" in out.getvalue()
    assert not default_storage.exists(name)
    assert not open_file(legacy.image.name).getexif()
    # Qayta ishga tushirish — master qayta yozilmaydi (sifat yo'qolmaydi), nomlar barqaror
    before = legacy.stored_files()
    with django_capture_on_commit_callbacks(execute=True):
        call_command("rebuild_part_images", stdout=io.StringIO())
    legacy.refresh_from_db()
    assert legacy.stored_files() == before
    assert all(default_storage.exists(n) for n in before)


def test_unprocessed_image_falls_back_to_original(part):
    name = default_storage.save(f"parts/{part.pk}/raw.jpg", io.BytesIO(make_bytes()))
    PartImage.objects.bulk_create([PartImage(part=part, image=name, is_primary=True)])
    image = PartImage.objects.get(part=part)
    card = image.card
    assert card.webp == "" and card.jpg.endswith("raw.jpg") and (card.width, card.height) == (640, 480)


# --- Asosiy rasm ------------------------------------------------------------------------------------------


def test_exactly_one_primary_image(part, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        first = add_image(part, sort_order=10)
        second = add_image(part, sort_order=20)
        third = add_image(part, sort_order=30, is_primary=True)
    primaries = list(PartImage.objects.filter(part=part, is_primary=True))
    assert primaries == [third]
    assert part.main_image == third
    assert [im.pk for im in Part.objects.prefetch_related("images").get(pk=part.pk).gallery()] == [
        third.pk, first.pk, second.pk,
    ]
    # Asosiy rasmni olib tashlab bo'lmaydi — yagona asosiy rasm o'zi bo'lib qoladi
    third.is_primary = False
    third.save()
    assert PartImage.objects.filter(part=part, is_primary=True).count() == 1
    # O'chirilsa — tartibdagi birinchisi asosiy bo'ladi
    with django_capture_on_commit_callbacks(execute=True):
        PartImage.objects.get(pk=third.pk).delete()
    assert list(PartImage.objects.filter(part=part, is_primary=True)) == [first]
    with pytest.raises(IntegrityError), transaction.atomic():
        PartImage.objects.filter(pk=second.pk).update(is_primary=True)


def test_alt_defaults_to_part_name(part):
    image = add_image(part)
    assert image.alt_text == "Brake pads"
    image.alt_en = "Front brake pads, set of 4"
    from django.utils import translation

    with translation.override("en"):
        assert image.alt_text == "Front brake pads, set of 4"


# --- Shablon tegi ---------------------------------------------------------------------------------------


def render(template, **context):
    return Template("{% load catalog_tags %}" + template).render(Context(context))


def test_part_picture_tag_card(part):
    image = add_image(part)
    html = render('{% part_picture image "card" %}', image=image)
    card, large = image.card, image.large
    assert html.startswith('<picture class="part-picture part-picture--card">')
    medium = image.rendition("medium")
    assert f'<source type="image/webp" srcset="{card.webp} 640w, {medium.webp} 960w, {large.webp} 1600w"' in html
    assert f'src="{card.jpg}"' in html and 'width="640" height="480"' in html
    assert 'loading="lazy"' in html and 'decoding="async"' in html and 'alt="Brake pads"' in html
    assert "sizes=" in html


def test_part_picture_tag_thumb_eager_class_alt(part):
    add_image(part)
    html = render('{% part_picture part "thumb" class="x" eager=True alt=title %}', part=part, title="A & B")
    assert 'class="part-picture part-picture--thumb x"' in html
    assert 'width="192" height="192"' in html and 'loading="eager" fetchpriority="high"' in html
    assert 'alt="A &amp; B"' in html and "sizes=" not in html


def test_part_picture_placeholder_uses_category_icon(part, monkeypatch):
    # Ikonka spraytda bo'lsa — kategoriya ikonkasi, bo'lmasa — "package"
    monkeypatch.setattr("apps.core.templatetags.ui.icon_names", lambda: frozenset({"disc", "package"}))
    category = Category.objects.create(name_uz="Tormoz", slug="tormoz-x", icon="disc")
    sub = Category.objects.create(name_uz="Kolodka", slug="kolodka-x", parent=category)
    part.category = sub
    part.save()
    html = render('{% part_picture part "card" %}', part=part)
    assert "part-picture--empty" in html and 'aria-label="Brake pads"' in html
    assert "#disc" in html and "aspect-ratio: 640 / 480" in html
    html = render('{% part_picture None "card" %}')
    assert "part-picture--empty" in html and "#package" in html
    monkeypatch.setattr("apps.core.templatetags.ui.icon_names", lambda: frozenset({"package"}))
    assert "#package" in render('{% part_picture part "card" %}', part=part)


def test_gallery_data(part):
    add_image(part, sort_order=10)
    add_image(part, sort_order=20)
    data = Part.objects.prefetch_related("images").get(pk=part.pk).gallery_data()
    assert len(data) == 2
    assert set(data[0]) == {"alt", "thumb", "card", "large"}
    assert data[0]["large"]["width"] == 1600 and data[0]["large"]["webp"].endswith(".webp")


# --- Oraliq o'lcham (medium): telefon 1600 px faylni yuklamasin -------------------------------------------


def test_medium_rendition_in_srcset_and_backfill(part):
    from django.core.management import call_command

    from apps.catalog.templatetags.catalog_tags import part_picture

    image = add_image(part)
    assert "-medium.webp 960w" in part_picture(image, "large")
    # Yangi o'lchamdan oldin yuklangan rasm: srcset'da asl fayl chiqmaydi, --missing uni to'ldiradi
    old = {k: v for k, v in image.renditions.items() if k != "medium"}
    PartImage.objects.filter(pk=image.pk).update(renditions=old)
    image.refresh_from_db()
    html = part_picture(image, "large")
    assert "960w" not in html and "640w" in html and "1600w" in html
    call_command("rebuild_part_images", "--missing")
    image.refresh_from_db()
    assert set(image.renditions) == set(pipeline.RENDITIONS)
