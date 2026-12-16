from django.db import migrations

TYPES = [
    ("car", "Yengil avtomobil", "Енгил автомобиль", "Легковой автомобиль", "Passenger car"),
    ("truck", "Yuk avtomobili", "Юк автомобили", "Грузовой автомобиль", "Truck"),
    ("bus", "Avtobus", "Автобус", "Автобус", "Bus"),
    ("special", "Maxsus texnika", "Махсус техника", "Спецтехника", "Special machinery"),
]


def seed(apps, schema_editor):
    VehicleType = apps.get_model("vehicles", "VehicleType")
    for index, (code, uz, cyrl, ru, en) in enumerate(TYPES, 1):
        VehicleType.objects.get_or_create(
            code=code,
            defaults=dict(name=uz, name_uz=uz, name_uz_cyrl=cyrl, name_ru=ru, name_en=en, sort_order=index * 10),
        )


class Migration(migrations.Migration):
    dependencies = [("vehicles", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
