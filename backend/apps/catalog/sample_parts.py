"""Katalog uchun 10 ta namunaviy qism — menejerlar haqiqiy qismlarni shularga qarab qo'shadi.

Raqamlar ochiq manbalardagi haqiqiy katalog raqamlari. Narx ataylab bo'sh: tasdiqlanmagan narx saytga yozilmaydi
("Narx so'rov bo'yicha" chiqadi). Rasmlar o'zimiz chizgan 3D tasvirlar (`assets/sample_parts/`), begona foto emas.
"""

from typing import NamedTuple

from django.core.files.base import ContentFile
from django.db import transaction

from apps.core.utils import clean_part_number, latin_to_cyrillic
from apps.vehicles.models import Make, VehicleModel, VehicleType

from .images import WATERMARK_PATH
from .models import Brand, Category, Part, PartCross, PartFitment, PartImage

IMAGES_DIR = WATERMARK_PATH.parent / "sample_parts"

NOTE = {
    "uz": "Rasm namuna uchun: qismning ko‘rinishi biroz farq qilishi mumkin. Mos kelishini VIN bo‘yicha tekshiramiz.",
    "ru": "Изображение для примера: внешний вид детали может немного отличаться. Совместимость проверяем по VIN.",
    "en": "The picture is an example: the part may look slightly different. We check the fit by VIN.",
}


class Sample(NamedTuple):
    brand: str
    is_original: bool
    number: str
    category: str  # kategoriya slug i
    image: str
    name: dict
    text: dict
    fits: tuple = ()  # (marka, model, yildan, yilgacha)


def _t(uz: str, ru: str, en: str) -> dict:
    return {"uz": uz, "ru": ru, "en": en}


SAMPLES = (
    Sample("Toyota", True, "43512-33140", "brake-discs", "brake-disc",
           _t("Oldingi tormoz diski", "Тормозной диск передний", "Front brake disc"),
           _t("Oldingi o‘q uchun shamollatiladigan tormoz diski. Bitta avtomobilga 2 dona kerak bo‘ladi, "
              "disklarni juft almashtirish tavsiya etiladi.",
              "Вентилируемый тормозной диск передней оси. На автомобиль нужно 2 шт., диски рекомендуется менять парой.",
              "Ventilated brake disc for the front axle. A car needs 2 pcs; we recommend replacing discs in pairs."),
           (("Toyota", "Camry", 2007, 2011),)),
    Sample("Toyota", True, "04465-33471", "brake-pads", "brake-pads",
           _t("Oldingi tormoz kolodkalari, komplekt", "Тормозные колодки передние, комплект", "Front brake pads, set"),
           _t("Oldingi o‘qning ikkala g‘ildiragi uchun bitta komplekt.",
              "Один комплект на оба колеса передней оси.",
              "One set for both wheels of the front axle."),
           (("Toyota", "Camry", 2012, 2017),)),
    Sample("Toyota", True, "90919-01275", "spark-plugs", "spark-plug",
           _t("Svecha (o‘t oldirish shami)", "Свеча зажигания", "Spark plug"),
           _t("1.8 litrli benzin dvigatellar uchun. Narx 1 dona uchun beriladi, dvigatelga 4 dona kerak bo‘ladi. "
              "Eski raqami: 90919-01253.",
              "Для бензиновых двигателей 1.8 л. Цена указывается за 1 шт., на двигатель нужно 4 шт. "
              "Старый номер: 90919-01253.",
              "For 1.8 l petrol engines. The price is per 1 pc; an engine needs 4 pcs. Old number: 90919-01253."),
           (("Toyota", "Corolla", 2009, 2013),)),
    Sample("BMW", True, "11427566327", "oil-filters", "oil-filter-kit",
           _t("Moy filtri, halqalari bilan", "Масляный фильтр с кольцами", "Oil filter kit with seals"),
           _t("Olti silindrli benzin dvigatellar uchun. Komplektda filtr, rezina halqa va mis shayba bor.",
              "Для шестицилиндровых бензиновых двигателей. В комплекте фильтр, резиновое кольцо и медная шайба.",
              "For six-cylinder petrol engines. The kit includes the filter, a rubber ring and a copper washer."),
           (("BMW", "3 Series", 2006, 2011),)),
    Sample("Mann-Filter", False, "HU 816 x", "oil-filters", "oil-filter-insert",
           _t("Moy filtri", "Масляный фильтр", "Oil filter"),
           _t("Original filtrning sifatli analogi, odatda narxi arzonroq bo‘ladi.",
              "Качественный аналог оригинального фильтра, обычно стоит дешевле.",
              "A quality analog of the original filter, usually cheaper."),
           (("BMW", "3 Series", 2006, 2011),)),
    Sample("Hyundai", True, "26300-35505", "oil-filters", "oil-filter-spin-on",
           _t("Moy filtri, burama", "Масляный фильтр, накручиваемый", "Spin-on oil filter"),
           _t("Buraladigan metall korpusli filtr. Har moy almashtirishda yangilanadi.",
              "Накручиваемый фильтр в металлическом корпусе. Меняется при каждой замене масла.",
              "Spin-on filter in a metal housing. Replaced at every oil change."),
           (("Hyundai", "Elantra", 2014, 2023), ("Hyundai", "Sonata", 2015, 2019))),
    Sample("Toyota", True, "87139-0E040", "cabin-filters", "cabin-filter",
           _t("Salon filtri", "Салонный фильтр", "Cabin air filter"),
           _t("Salonga kiradigan havoni chang va gulchangdan tozalaydi.",
              "Очищает поступающий в салон воздух от пыли и пыльцы.",
              "Cleans the air entering the cabin from dust and pollen."),
           (("Toyota", "Camry", 2018, 2022),)),
    Sample("KYB", False, "339024", "shock-absorbers", "shock-absorber",
           _t("Oldingi chap amortizator", "Амортизатор передний левый", "Front left shock absorber"),
           _t("Gaz-moyli amortizator, oldingi chap tomon uchun. Amortizatorlarni juft almashtirish tavsiya etiladi.",
              "Газомасляный амортизатор, передний левый. Амортизаторы рекомендуется менять парой.",
              "Gas-oil shock absorber for the front left side. We recommend replacing shock absorbers in pairs."),
           (("Toyota", "Camry", 2007, 2011),)),
    Sample("Gates", False, "K060923", "drive-belts", "drive-belt",
           _t("Agregat remeni, 6 qatorli", "Ремень навесного оборудования, 6 ручьёв", "Drive belt, 6 ribs"),
           _t("Generator, konditsioner va boshqa agregatlarni aylantiradi. Uzunligi taxminan 2345 mm. "
              "Buyurtmadan oldin eski remen uzunligi bilan solishtiriladi.",
              "Приводит генератор, кондиционер и другие агрегаты. Длина около 2345 мм. "
              "Перед заказом сверяем с длиной старого ремня.",
              "Drives the alternator, air conditioner and other units. Length is about 2345 mm. "
              "We compare it with the old belt before ordering.")),
    Sample("Bosch", False, "3 397 118 979", "wiper-blades", "wiper-blades",
           _t("Dvornik cho‘tkalari, 600 va 475 mm", "Щётки стеклоочистителя, 600 и 475 мм", "Wiper blades, 600 and 475 mm"),
           _t("Karkassiz cho‘tkalar, komplektda 2 dona: haydovchi va yo‘lovchi tomoni uchun.",
              "Бескаркасные щётки, в комплекте 2 шт.: для водительской и пассажирской стороны.",
              "Frameless blades, 2 pcs in the set: for the driver and passenger sides.")),
)
ANALOGS = ((("BMW", "11427566327"), ("Mann-Filter", "HU 816 x")),)


def _fill(part: Part, field: str, texts: dict) -> None:
    for lang, value in texts.items():
        setattr(part, f"{field}_{lang}", value)
    setattr(part, f"{field}_uz_cyrl", latin_to_cyrillic(texts["uz"]))


def seed_sample_parts() -> tuple[int, int]:
    """Yo'q qismlarni qo'shadi; bazada bor qismga (menejer tahrirlagan bo'lishi mumkin) tegmaydi.
    Qaytaradi: (yangi, oldindan bor)."""
    created = existing = 0
    car = VehicleType.objects.filter(code="car").first()
    parts: dict[tuple[str, str], Part] = {}
    for sample in SAMPLES:
        with transaction.atomic():
            brand = Brand.objects.filter(name__iexact=sample.brand).first() or Brand.objects.create(
                name=sample.brand, is_original=sample.is_original)
            part = Part.objects.filter(brand=brand, number_clean=clean_part_number(sample.number)).first()
            if part:
                existing += 1
                continue
            part = Part(brand=brand, number=sample.number, vehicle_type=car, show_in_catalog=True,
                        category=Category.objects.filter(slug=sample.category).first())
            _fill(part, "name", sample.name)
            _fill(part, "description", {lang: f"{text}\n\n{NOTE[lang]}" for lang, text in sample.text.items()})
            part.save()
            for make_name, model_name, year_from, year_to in sample.fits:
                make = Make.objects.filter(name=make_name).first()
                model = VehicleModel.objects.filter(make=make, name=model_name).first() if make else None
                if model:  # ma'lumotnomada yo'q model o'ylab topilmaydi
                    PartFitment.objects.create(part=part, make=make, model=model, year_from=year_from,
                                               year_to=year_to, note="namuna: ochiq manba")
            data = (IMAGES_DIR / f"{sample.image}.webp").read_bytes()
            PartImage.objects.create(part=part, image=ContentFile(data, name=f"{sample.image}.webp"), is_primary=True)
            parts[sample.brand, sample.number] = part
            created += 1
    for left, right in ANALOGS:
        if left in parts and right in parts:
            PartCross.objects.get_or_create(part=parts[left], analog=parts[right],
                                            defaults={"source": PartCross.Source.CATALOG})
    return created, existing
