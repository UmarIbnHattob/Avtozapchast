"""Qism admin paneli: bir nechta rasmni birdan yuklash, asosiy rasm, ro'yxatdagi kichik rasm."""

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image, ImageDraw

from apps.catalog.models import Brand, Part, PartImage

pytestmark = pytest.mark.django_db


def photo(name="p.jpg", size=(900, 700), fmt="JPEG"):
    im = Image.new("RGB", size, "white")
    ImageDraw.Draw(im).rectangle((200, 150, 700, 550), fill=(30, 30, 40))
    buf = io.BytesIO()
    im.save(buf, fmt)
    return SimpleUploadedFile(name, buf.getvalue(), content_type=f"image/{fmt.lower()}")


def form_data(brand, **extra):
    data = {
        "brand": brand.pk, "number": "04465-60320", "name_uz": "Tormoz kolodkasi", "name_uz_cyrl": "",
        "name_ru": "", "name_en": "", "description_uz": "", "description_uz_cyrl": "", "description_ru": "",
        "description_en": "", "show_in_catalog": "on",
    }
    for prefix in ("images", "fitments", "cross_as_part"):
        data.update({f"{prefix}-TOTAL_FORMS": "0", f"{prefix}-INITIAL_FORMS": "0",
                     f"{prefix}-MIN_NUM_FORMS": "0", f"{prefix}-MAX_NUM_FORMS": "1000"})
    data.update(extra)
    return data


def test_part_admin_multi_upload_creates_processed_images(admin_client):
    brand = Brand.objects.create(name="Toyota")
    data = form_data(brand, upload_images=[photo("a.jpg"), photo("b.png", fmt="PNG"), photo("c.jpg")])
    response = admin_client.post(reverse("admin:catalog_part_add"), data, follow=True)
    assert response.status_code == 200, response.content[:2000]
    part = Part.objects.get(number_clean="0446560320")
    images = list(part.images.order_by("sort_order"))
    assert len(images) == 3 and all(im.is_processed for im in images)
    assert [im.is_primary for im in images] == [True, False, False]
    assert len({im.sort_order for im in images}) == 3

    # Ro'yxatda asosiy rasmning kichik nusxasi
    html = admin_client.get(reverse("admin:catalog_part_changelist")).content.decode()
    assert images[0].thumb.jpg in html

    # O'zgartirish sahifasi — oldindan ko'rish (preview) bilan
    html = admin_client.get(reverse("admin:catalog_part_change", args=[part.pk])).content.decode()
    assert "catalog/admin/part_images.js" in html and images[1].thumb.jpg in html


def test_part_admin_rejects_bad_files_with_names(admin_client):
    brand = Brand.objects.create(name="Toyota")
    tiny = photo("tiny.jpg", size=(200, 150))
    junk = SimpleUploadedFile("junk.jpg", b"not an image", content_type="image/jpeg")
    response = admin_client.post(reverse("admin:catalog_part_add"), form_data(brand, upload_images=[tiny, junk]))
    assert response.status_code == 200
    errors = " ".join(response.context["adminform"].form.errors.get("upload_images", []))
    assert "tiny.jpg" in errors
    assert not Part.objects.exists() and not PartImage.objects.exists()


def test_inline_allows_only_one_primary(admin_client):
    brand = Brand.objects.create(name="Toyota")
    part = Part.objects.create(brand=brand, number="X100", name="Part")
    first = PartImage.objects.create(part=part, image=photo("1.jpg"), sort_order=10)
    second = PartImage.objects.create(part=part, image=photo("2.jpg"), sort_order=20)
    data = form_data(brand, number="X100", **{
        "images-TOTAL_FORMS": "2", "images-INITIAL_FORMS": "2",
        "images-0-id": first.pk, "images-0-part": part.pk, "images-0-is_primary": "on", "images-0-sort_order": 10,
        "images-1-id": second.pk, "images-1-part": part.pk, "images-1-is_primary": "on", "images-1-sort_order": 20,
    })
    for i in (0, 1):
        for lang in ("uz", "uz_cyrl", "ru", "en"):
            data[f"images-{i}-alt_{lang}"] = ""
    response = admin_client.post(reverse("admin:catalog_part_change", args=[part.pk]), data)
    assert response.status_code == 200
    image_formset = next(f.formset for f in response.context["inline_admin_formsets"] if f.formset.prefix == "images")
    assert len(image_formset.non_form_errors()) == 1
    # Ikkinchisini asosiy qilish
    data.pop("images-0-is_primary")
    response = admin_client.post(reverse("admin:catalog_part_change", args=[part.pk]), data)
    assert response.status_code == 302
    assert list(PartImage.objects.filter(part=part, is_primary=True)) == [second]
