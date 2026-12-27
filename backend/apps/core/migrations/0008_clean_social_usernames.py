from django.core.cache import cache
from django.db import migrations

from apps.core.utils import clean_social_username


def clean(apps, schema_editor):
    """Sozlamada username o'rniga to'liq havola saqlangan bo'lsa tuzatadi (saytda "t.me/https://t.me/..." chiqardi)."""
    for obj in apps.get_model("core", "BusinessSettings").objects.all():
        obj.telegram_username = clean_social_username(obj.telegram_username)
        obj.instagram_username = clean_social_username(obj.instagram_username)
        obj.save(update_fields=["telegram_username", "instagram_username"])
    cache.delete("core:business_settings")


class Migration(migrations.Migration):
    dependencies = [("core", "0007_counter_verbose_names")]
    operations = [migrations.RunPython(clean, migrations.RunPython.noop)]
