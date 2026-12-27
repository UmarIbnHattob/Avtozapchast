"""Rollar: yagona ega, adminlar guruhi, Django admin'da faqat ega xodimlarni boshqaradi, create_manager --owner."""

import io

import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.roles import ADMIN_GROUP_NAME

pytestmark = pytest.mark.django_db

PASSWORD = "Parol-12345"


@pytest.fixture
def owner(django_user_model):
    return django_user_model.objects.create_user(
        username="ega", password=PASSWORD, role="owner", telegram_id=999, first_name="Ega"
    )


@pytest.fixture
def admin_member(django_user_model):
    return django_user_model.objects.create_user(username="adm", password=PASSWORD, role="admin", is_staff=True)


# --- Model ------------------------------------------------------------------------------------------


def test_owner_is_superuser_and_staff(owner):
    owner.refresh_from_db()
    assert owner.is_owner and owner.is_superuser and owner.is_staff and owner.is_admin_role


def test_single_owner_db_constraint(owner, django_user_model):
    with pytest.raises(IntegrityError), transaction.atomic():
        django_user_model.objects.create_user(username="ikkinchi", password=PASSWORD, role="owner")


def test_single_owner_validation(owner):
    other = User(username="ikkinchi", role=User.Role.OWNER)
    with pytest.raises(ValidationError) as exc:
        other.full_clean(exclude=["password"])
    assert "role" in exc.value.message_dict


def test_owner_cannot_be_deactivated_by_validation(owner):
    owner.is_active = False
    with pytest.raises(ValidationError) as exc:
        owner.full_clean(exclude=["password"])
    assert "is_active" in exc.value.message_dict


def test_non_owner_is_never_superuser(django_user_model):
    user = django_user_model.objects.create_user(username="x", password=PASSWORD, role="admin", is_superuser=True)
    user.refresh_from_db()
    assert not user.is_superuser and user.is_admin_role and not user.is_owner


def test_createsuperuser_creates_owner(django_user_model):
    user = django_user_model.objects.create_superuser(username="boss", password=PASSWORD)
    assert user.role == "owner" and user.is_superuser


def test_admin_group_has_permissions_and_membership(admin_member, manager_user):
    group = Group.objects.get(name=ADMIN_GROUP_NAME)
    codenames = set(group.permissions.values_list("codename", flat=True))
    assert {"change_businesssettings", "change_part", "add_supplier", "change_page", "add_holiday"} <= codenames
    assert not codenames & {"add_user", "change_user", "delete_user", "change_group", "add_permission"}
    assert admin_member.groups.filter(name=ADMIN_GROUP_NAME).exists()
    assert not admin_member.is_superuser
    assert admin_member.has_perm("core.change_businesssettings")
    assert admin_member.has_perm("catalog.add_part")
    assert not admin_member.has_perm("accounts.change_user")
    assert not manager_user.groups.exists()
    assert not manager_user.has_perm("core.change_businesssettings")


def test_role_change_updates_group(admin_member):
    admin_member.role = User.Role.MANAGER
    admin_member.save()
    assert not admin_member.groups.filter(name=ADMIN_GROUP_NAME).exists()
    admin_member.role = User.Role.ADMIN
    admin_member.save()
    assert admin_member.groups.filter(name=ADMIN_GROUP_NAME).exists()


# --- Django admin -----------------------------------------------------------------------------------


def test_manager_has_no_django_admin_access(client, manager_user):
    client.force_login(manager_user)
    # Kirgan, lekin roli yetmaydi: qayta kirish so'ralmaydi (aylanib qolmaydi) — tushunarli 403
    response = client.get(reverse("admin:catalog_part_changelist"), follow=True)
    assert response.status_code == 403 and len(response.redirect_chain) == 1
    assert "manager/403.html" in [t.name for t in response.templates]


def test_admin_has_django_admin_access_but_not_staff(client, admin_member, manager_user):
    client.force_login(admin_member)
    assert client.get(reverse("admin:index")).url == reverse("manager:more")
    assert client.get(reverse("admin:catalog_part_changelist")).status_code == 200
    assert client.get(reverse("admin:core_businesssettings_changelist")).url == reverse("manager:settings")
    # Xodimlar va guruhlar — yo'q
    assert client.get(reverse("admin:accounts_user_changelist"), follow=True).status_code == 403
    assert client.get(reverse("admin:accounts_user_add")).status_code == 403
    assert client.get(reverse("admin:auth_group_changelist")).status_code == 403
    response = client.post(reverse("admin:accounts_user_change", args=[manager_user.pk]), {
        "username": "menejer", "role": "admin", "is_active": "on",
    })
    assert response.status_code == 403
    manager_user.refresh_from_db()
    assert manager_user.role == "manager"
    # O'z profilini o'zgartira olmaydi (rolni ko'tarish urinishi)
    response = client.post(reverse("admin:accounts_user_change", args=[admin_member.pk]), {
        "username": "adm", "role": "owner", "is_active": "on", "is_superuser": "on",
    })
    assert response.status_code == 403
    admin_member.refresh_from_db()
    assert admin_member.role == "admin" and not admin_member.is_superuser
    assert client.post(reverse("admin:accounts_user_delete", args=[manager_user.pk]), {"post": "yes"}).status_code == 403
    assert User.objects.filter(pk=manager_user.pk).exists()


def test_admin_can_view_own_profile_only(client, admin_member, manager_user):
    client.force_login(admin_member)
    assert client.get(reverse("admin:accounts_user_change", args=[admin_member.pk])).status_code == 200
    assert client.get(reverse("admin:accounts_user_change", args=[manager_user.pk])).status_code == 403


def test_owner_manages_staff_in_django_admin(client, owner, manager_user):
    client.force_login(owner)
    assert client.get(reverse("admin:accounts_user_changelist")).url == reverse("manager:staff")
    response = client.post(reverse("admin:accounts_user_add"), {
        "username": "yangi", "usable_password": "true", "password1": "Kuchli-Parol-2026",
        "password2": "Kuchli-Parol-2026", "first_name": "Yangi", "role": "admin", "phone": "", "telegram_id": "",
    })
    assert response.status_code == 302, response.content.decode()[:2000]
    new = User.objects.get(username="yangi")
    assert new.role == "admin" and not new.is_superuser and new.is_staff
    assert new.groups.filter(name=ADMIN_GROUP_NAME).exists()
    # Ikkinchi ega yaratib bo'lmaydi
    response = client.post(reverse("admin:accounts_user_change", args=[manager_user.pk]), {
        "username": "menejer", "role": "owner", "is_active": "on", "receives_notifications": "on",
        "date_joined_0": "2026-01-01", "date_joined_1": "10:00:00",
    })
    assert response.status_code == 200  # shakl xatosi bilan qaytadi
    manager_user.refresh_from_db()
    assert manager_user.role == "manager"


def test_owner_cannot_delete_or_demote_self_in_django_admin(client, owner):
    client.force_login(owner)
    assert client.post(reverse("admin:accounts_user_delete", args=[owner.pk]), {"post": "yes"}).status_code == 403
    # Bulk o'chirish ham egani o'chirmaydi
    client.post(reverse("admin:accounts_user_changelist"), {
        "action": "delete_selected", "_selected_action": [owner.pk], "post": "yes",
    })
    assert User.objects.filter(pk=owner.pk).exists()
    # Rol va faollik — faqat o'qish uchun
    response = client.get(reverse("admin:accounts_user_change", args=[owner.pk]))
    form = response.context["adminform"].form
    assert "role" not in form.fields and "is_active" not in form.fields and "is_superuser" not in form.fields


# --- create_manager ---------------------------------------------------------------------------------


def test_create_manager_owner_and_transfer(django_user_model):
    out = io.StringIO()
    call_command("create_manager", "boss", "Kuchli-Parol-2026", "--owner", "--telegram-id", "555", stdout=out)
    boss = django_user_model.objects.get(username="boss")
    assert boss.is_owner and boss.is_superuser and boss.telegram_id == 555

    # Ikkinchi ega — rad etiladi
    with pytest.raises(CommandError):
        call_command("create_manager", "other", "Kuchli-Parol-2026", "--owner", stdout=io.StringIO())
    assert not django_user_model.objects.filter(username="other").exists()

    # Egalikni o'tkazish: eski ega admin bo'ladi
    call_command("create_manager", "other", "Kuchli-Parol-2026", "--owner", "--transfer-owner", stdout=io.StringIO())
    boss.refresh_from_db()
    other = django_user_model.objects.get(username="other")
    assert other.is_owner and other.is_superuser
    assert boss.role == "admin" and not boss.is_superuser
    assert django_user_model.objects.filter(role="owner").count() == 1

    # Egani --admin bilan pastga tushirib bo'lmaydi
    with pytest.raises(CommandError):
        call_command("create_manager", "other", "--admin", "--no-input", stdout=io.StringIO())
    with pytest.raises(CommandError):
        call_command("create_manager", "x", "Kuchli-Parol-2026", "--transfer-owner", stdout=io.StringIO())


def test_create_manager_owner_demotes_legacy_superusers(django_user_model):
    legacy = django_user_model.objects.create_user(username="old", password=PASSWORD, role="admin")
    django_user_model.objects.filter(pk=legacy.pk).update(is_superuser=True)  # eski usulda yaratilgan admin
    call_command("create_manager", "boss", "Kuchli-Parol-2026", "--owner", stdout=io.StringIO())
    legacy.refresh_from_db()
    assert not legacy.is_superuser and legacy.role == "admin"


def test_bot_recognises_owner_as_staff(owner):
    import sys
    from pathlib import Path

    root = str(Path(__file__).resolve().parents[4])
    if root not in sys.path:
        sys.path.insert(0, root)
    from bot import services as bot_services

    assert bot_services.get_manager(999) == owner
