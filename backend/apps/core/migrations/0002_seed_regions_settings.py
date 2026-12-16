"""Boshlang'ich ma'lumot: viloyatlar va biznes sozlamalari yozuvi."""

from django.db import migrations

REGIONS = [
    # (uz, uz-cyrl, ru, en)
    ("Toshkent shahri", "Тошкент шаҳри", "город Ташкент", "Tashkent City"),
    ("Toshkent viloyati", "Тошкент вилояти", "Ташкентская область", "Tashkent Region"),
    ("Andijon viloyati", "Андижон вилояти", "Андижанская область", "Andijan Region"),
    ("Buxoro viloyati", "Бухоро вилояти", "Бухарская область", "Bukhara Region"),
    ("Farg‘ona viloyati", "Фарғона вилояти", "Ферганская область", "Fergana Region"),
    ("Jizzax viloyati", "Жиззах вилояти", "Джизакская область", "Jizzakh Region"),
    ("Xorazm viloyati", "Хоразм вилояти", "Хорезмская область", "Khorezm Region"),
    ("Namangan viloyati", "Наманган вилояти", "Наманганская область", "Namangan Region"),
    ("Navoiy viloyati", "Навоий вилояти", "Навоийская область", "Navoi Region"),
    ("Qashqadaryo viloyati", "Қашқадарё вилояти", "Кашкадарьинская область", "Kashkadarya Region"),
    ("Samarqand viloyati", "Самарқанд вилояти", "Самаркандская область", "Samarkand Region"),
    ("Sirdaryo viloyati", "Сирдарё вилояти", "Сырдарьинская область", "Syrdarya Region"),
    ("Surxondaryo viloyati", "Сурхондарё вилояти", "Сурхандарьинская область", "Surkhandarya Region"),
    ("Qoraqalpog‘iston Respublikasi", "Қорақалпоғистон Республикаси", "Республика Каракалпакстан", "Republic of Karakalpakstan"),
]


def seed(apps, schema_editor):
    Region = apps.get_model("core", "Region")
    BusinessSettings = apps.get_model("core", "BusinessSettings")
    if not Region.objects.exists():
        for index, (uz, cyrl, ru, en) in enumerate(REGIONS, 1):
            Region.objects.create(
                name=uz, name_uz=uz, name_uz_cyrl=cyrl, name_ru=ru, name_en=en, sort_order=index * 10
            )
    BusinessSettings.objects.get_or_create(pk=1)


class Migration(migrations.Migration):
    dependencies = [("core", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
