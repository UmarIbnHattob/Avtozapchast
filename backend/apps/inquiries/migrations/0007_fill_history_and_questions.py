"""Eski variantlarga tozalangan raqam (narx tarixi uchun) va boshlang'ich tayyor savollar."""

from django.db import migrations

from apps.core.utils import clean_part_number

# (tugma, matn) — uz, uz_cyrl, ru, en
QUESTIONS = (
    (
        ("VIN raqami", "VIN рақами", "VIN-номер", "VIN number"),
        (
            "Iltimos, avtomobilning VIN raqamini yoki texpasport rasmini yuboring.",
            "Илтимос, автомобилнинг VIN рақамини ёки техпаспорт расмини юборинг.",
            "Пришлите, пожалуйста, VIN-номер автомобиля или фото техпаспорта.",
            "Please send the VIN of the car or a photo of the vehicle registration.",
        ),
    ),
    (
        ("Chap yoki o‘ng", "Чап ёки ўнг", "Левая или правая", "Left or right"),
        (
            "Qism qaysi tomonga kerak: chapga, o‘ngga yoki ikkalasigami?",
            "Қисм қайси томонга керак: чапга, ўнгга ёки иккаласигами?",
            "На какую сторону нужна деталь: левую, правую или обе?",
            "Which side do you need the part for: left, right or both?",
        ),
    ),
    (
        ("Old yoki orqa", "Олд ёки орқа", "Перед или зад", "Front or rear"),
        (
            "Qism oldingi tomonga kerakmi yoki orqa tomongami?",
            "Қисм олдинги томонга керакми ёки орқа томонгами?",
            "Деталь нужна на переднюю или заднюю часть?",
            "Do you need the part for the front or the rear?",
        ),
    ),
    (
        ("Eski qism rasmi", "Эски қисм расми", "Фото старой детали", "Photo of the old part"),
        (
            "Eski qismning rasmini yuboring. Ustidagi raqami ko‘rinib tursin.",
            "Эски қисмнинг расмини юборинг. Устидаги рақами кўриниб турсин.",
            "Пришлите фото старой детали. Номер на ней должен быть виден.",
            "Please send a photo of the old part. The number on it should be visible.",
        ),
    ),
    (
        ("Original yoki analog", "Оригинал ёки аналог", "Оригинал или аналог", "Original or analog"),
        (
            "Faqat original kerakmi yoki sifatli analog ham bo‘ladimi?",
            "Фақат оригинал керакми ёки сифатли аналог ҳам бўладими?",
            "Нужен только оригинал или подойдёт качественный аналог?",
            "Do you need the original only, or is a good analog fine too?",
        ),
    ),
    (
        ("Yili va dvigateli", "Йили ва двигатели", "Год и двигатель", "Year and engine"),
        (
            "Avtomobilning yili va dvigatel hajmini yozing.",
            "Автомобилнинг йили ва двигатель ҳажмини ёзинг.",
            "Напишите год выпуска и объём двигателя автомобиля.",
            "Please write the year and the engine size of the car.",
        ),
    ),
    (
        ("Nechta kerak", "Нечта керак", "Сколько штук", "How many"),
        (
            "Bu qismdan nechta kerak?",
            "Бу қисмдан нечта керак?",
            "Сколько штук вам нужно?",
            "How many pieces do you need?",
        ),
    ),
)
LANGS = ("uz", "uz_cyrl", "ru", "en")


def fill(apps, schema_editor):
    Quote = apps.get_model("inquiries", "Quote")
    changed = []
    for quote in Quote.objects.exclude(part_number="").only("pk", "part_number").iterator():
        quote.number_clean = clean_part_number(quote.part_number)
        changed.append(quote)
    Quote.objects.bulk_update(changed, ["number_clean"], batch_size=500)

    ReplyTemplate = apps.get_model("inquiries", "ReplyTemplate")
    if ReplyTemplate.objects.exists():
        return
    for order, (titles, texts) in enumerate(QUESTIONS, 1):
        ReplyTemplate.objects.create(
            title=titles[0], text=texts[0], sort_order=order * 10,
            **{f"title_{lang}": value for lang, value in zip(LANGS, titles)},
            **{f"text_{lang}": value for lang, value in zip(LANGS, texts)},
        )


class Migration(migrations.Migration):

    dependencies = [("inquiries", "0006_replytemplate_quote_number_clean")]

    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
