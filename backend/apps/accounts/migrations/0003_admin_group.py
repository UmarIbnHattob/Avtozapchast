""""Admins" guruhi va uning Django admin huquqlari (ro'yxat: apps/accounts/roles.py).

Huquqlar odatda `post_migrate` da yaratiladi — toza bazada ular hali yo'q, shuning uchun shu yerda yaratib olinadi.
Mavjud admin rolidagi xodimlar guruhga qo'shiladi. Superuser holati o'zgartirilmaydi (egasi
`create_manager <login> --owner` bilan belgilanadi; boshqa superuserlar shunda oddiy adminga aylanadi).
"""

from django.contrib.auth.management import create_permissions
from django.db import DEFAULT_DB_ALIAS, migrations

from apps.accounts.roles import ADMIN_GROUP_NAME, sync_admin_group


def forwards(apps, schema_editor):
    using = schema_editor.connection.alias if schema_editor is not None else DEFAULT_DB_ALIAS
    for app_config in apps.get_app_configs():
        # Tarixiy ilova konfiguratsiyasida models_module yo'q — create_permissions uni talab qiladi
        original = getattr(app_config, "models_module", None)
        app_config.models_module = original or True
        try:
            create_permissions(app_config, apps=apps, verbosity=0, using=using)
        finally:
            app_config.models_module = original
    sync_admin_group(apps.get_model("auth", "Group"), apps.get_model("auth", "Permission"),
                     apps.get_model("accounts", "User"))


def backwards(apps, schema_editor):
    apps.get_model("auth", "Group").objects.filter(name=ADMIN_GROUP_NAME).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_owner_role"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
        ("core", "0003_verbose_names"),
        ("catalog", "0002_verbose_names"),
        ("suppliers", "0001_initial"),
        ("vehicles", "0003_verbose_names"),
        ("pages", "0001_initial"),
        ("customers", "0002_telegram_verification"),
        ("inquiries", "0002_inquiry_notify_chat_id"),
        ("orders", "0002_order_notify_chat_id"),
    ]

    operations = [migrations.RunPython(forwards, backwards)]
