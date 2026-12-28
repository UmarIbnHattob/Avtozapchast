"""Menejer paneli: Xodimlar (faqat ega) va Biznes sozlamalari (ega va adminlar)."""

from decimal import Decimal

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.roles import ADMIN_GROUP_NAME
from apps.core.models import BusinessSettings
from apps.manager.staff_views import NEW_PASSWORD_SESSION_KEY

pytestmark = pytest.mark.django_db

PASSWORD = "Parol-12345"


@pytest.fixture
def owner(django_user_model):
    return django_user_model.objects.create_user(username="ega", password=PASSWORD, role="owner", first_name="Ega")


@pytest.fixture
def admin_member(django_user_model):
    return django_user_model.objects.create_user(username="adm", password=PASSWORD, role="admin", is_staff=True)


@pytest.fixture
def owner_client(client, owner):
    client.force_login(owner)
    return client


def _add_data(**extra):
    data = {
        "first_name": "Vali", "username": "vali", "role": "manager", "telegram_id": "123456789", "phone": "",
        "receives_notifications": "on", "password": "",
    }
    data.update(extra)
    return data


# --- Kirish huquqi ------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["staff", "staff_add"])
def test_staff_pages_owner_only(client, owner, admin_member, manager_user, name):
    url = reverse(f"manager:{name}")
    client.force_login(manager_user)
    assert client.get(url).status_code == 403
    client.force_login(admin_member)
    assert client.get(url).status_code == 403
    client.force_login(owner)
    assert client.get(url).status_code == 200


def test_staff_anonymous_redirected_to_login(client):
    response = client.get(reverse("manager:staff"))
    assert response.status_code == 302 and reverse("manager:login") in response["Location"]


@pytest.mark.parametrize("role", ["admin", "manager"])
def test_staff_cannot_add_or_edit_staff_via_panel(client, admin_member, manager_user, role):
    admin_member.role = role
    admin_member.save()
    client.force_login(admin_member)
    assert client.post(reverse("manager:staff_add"), _add_data()).status_code == 403
    assert not User.objects.filter(username="vali").exists()
    # O'zini ko'tarish urinishi
    response = client.post(reverse("manager:staff_edit", args=[admin_member.pk]), {
        "first_name": "A", "role": "owner", "receives_notifications": "on",
    })
    assert response.status_code == 403
    for name in ("staff_toggle_active", "staff_password"):
        assert client.post(reverse(f"manager:{name}", args=[manager_user.pk]), {}).status_code == 403
    admin_member.refresh_from_db()
    manager_user.refresh_from_db()
    assert admin_member.role == role and not admin_member.is_superuser
    assert manager_user.is_active and manager_user.check_password(PASSWORD)


def test_more_page_links(client, owner, admin_member, manager_user):
    client.force_login(owner)
    content = client.get(reverse("manager:more")).content.decode()
    assert reverse("manager:staff") in content and reverse("manager:settings") in content
    client.force_login(admin_member)
    content = client.get(reverse("manager:more")).content.decode()
    assert reverse("manager:staff") not in content and reverse("manager:settings") in content
    assert reverse("admin:accounts_user_changelist") not in content
    client.force_login(manager_user)
    content = client.get(reverse("manager:more")).content.decode()
    assert reverse("manager:staff") not in content and reverse("manager:settings") in content


# --- Ega: qo'shish, tahrirlash, bloklash, parol ----------------------------------------------------------


def test_owner_adds_manager_with_generated_password(owner_client):
    response = owner_client.post(reverse("manager:staff_add"), _add_data())
    user = User.objects.get(username="vali")
    assert response.status_code == 302
    assert response["Location"] == reverse("manager:staff_password_shown", args=[user.pk])
    assert user.role == "manager" and user.is_staff and user.is_active and not user.is_superuser
    assert user.telegram_id == 123456789 and user.receives_notifications
    password = owner_client.session[NEW_PASSWORD_SESSION_KEY]["password"]
    assert user.check_password(password)

    page = owner_client.get(response["Location"])
    assert page.status_code == 200 and password in page.content.decode()
    assert "no-cache" in page["Cache-Control"] or "no-store" in page["Cache-Control"]
    # Faqat bir marta ko'rsatiladi
    again = owner_client.get(response["Location"])
    assert again.status_code == 302 and password not in again.content.decode()


def test_owner_adds_admin_with_own_password(owner_client):
    response = owner_client.post(reverse("manager:staff_add"), _add_data(
        username="adm2", role="admin", telegram_id="", password="Kuchli-Parol-2026"))
    assert response.status_code == 302 and response["Location"] == reverse("manager:staff")
    user = User.objects.get(username="adm2")
    assert user.role == "admin" and not user.is_superuser and user.is_staff
    assert user.check_password("Kuchli-Parol-2026")
    assert user.groups.filter(name=ADMIN_GROUP_NAME).exists()
    assert NEW_PASSWORD_SESSION_KEY not in owner_client.session


def test_owner_cannot_create_second_owner(owner_client):
    response = owner_client.post(reverse("manager:staff_add"), _add_data(role="owner"))
    assert response.status_code == 200
    assert not User.objects.filter(username="vali").exists()
    assert User.objects.filter(role="owner").count() == 1


@pytest.mark.parametrize("extra", [
    {"telegram_id": "-100123"},  # guruh chati
    {"telegram_id": "abc"},
    {"telegram_id": "111"},  # manager_user ga biriktirilgan
    {"username": "Menejer"},  # band (katta-kichik harf farqsiz)
    {"username": "bo sh"},
    {"first_name": ""},
    {"password": "123"},  # zaif parol
])
def test_add_staff_validation(owner_client, manager_user, extra):
    count = User.objects.count()
    response = owner_client.post(reverse("manager:staff_add"), _add_data(**extra))
    assert response.status_code == 200
    assert User.objects.count() == count


def test_owner_edits_staff_role_and_telegram(owner_client, manager_user):
    url = reverse("manager:staff_edit", args=[manager_user.pk])
    assert owner_client.get(url).status_code == 200
    response = owner_client.post(url, {
        "first_name": "Menejer Ali", "role": "admin", "telegram_id": "222", "phone": "+998901112233",
    })
    assert response.status_code == 302
    manager_user.refresh_from_db()
    assert manager_user.role == "admin" and manager_user.telegram_id == 222 and not manager_user.receives_notifications
    assert not manager_user.is_superuser
    assert manager_user.groups.filter(name=ADMIN_GROUP_NAME).exists()
    # Ega rolini berib bo'lmaydi
    response = owner_client.post(url, {"first_name": "X", "role": "owner", "telegram_id": "222"})
    assert response.status_code == 200
    manager_user.refresh_from_db()
    assert manager_user.role == "admin"


def test_owner_cannot_demote_or_block_self(owner_client, owner):
    url = reverse("manager:staff_edit", args=[owner.pk])
    response = owner_client.get(url)
    assert "role" not in response.context["form"].fields
    response = owner_client.post(url, {"first_name": "Ega", "role": "manager", "telegram_id": "777",
                                       "receives_notifications": "on"})
    assert response.status_code == 302
    owner.refresh_from_db()
    assert owner.role == "owner" and owner.is_superuser and owner.telegram_id == 777

    response = owner_client.post(reverse("manager:staff_toggle_active", args=[owner.pk]))
    assert response.status_code == 302
    owner.refresh_from_db()
    assert owner.is_active


def test_owner_blocks_and_restores_staff(owner_client, client, manager_user):
    url = reverse("manager:staff_toggle_active", args=[manager_user.pk])
    assert owner_client.get(url).status_code == 405
    owner_client.post(url)
    manager_user.refresh_from_db()
    assert not manager_user.is_active
    owner_client.post(url)
    manager_user.refresh_from_db()
    assert manager_user.is_active


def test_blocked_staff_loses_panel_access(client, owner, manager_user):
    client.force_login(manager_user)
    assert client.get(reverse("manager:dashboard")).status_code == 200
    manager_user.is_active = False
    manager_user.save()
    assert client.get(reverse("manager:dashboard")).status_code == 302


def test_owner_resets_password(owner_client, manager_user):
    url = reverse("manager:staff_password", args=[manager_user.pk])
    response = owner_client.post(url, {"password": ""})
    assert response["Location"] == reverse("manager:staff_password_shown", args=[manager_user.pk])
    password = owner_client.session[NEW_PASSWORD_SESSION_KEY]["password"]
    manager_user.refresh_from_db()
    assert manager_user.check_password(password) and not manager_user.check_password(PASSWORD)

    owner_client.post(url, {"password": "Boshqa-Parol-2026"})
    manager_user.refresh_from_db()
    assert manager_user.check_password("Boshqa-Parol-2026")
    # Zaif parol qabul qilinmaydi
    owner_client.post(url, {"password": "1"})
    manager_user.refresh_from_db()
    assert manager_user.check_password("Boshqa-Parol-2026")


def test_owner_changes_own_password_stays_signed_in(owner_client, owner):
    owner_client.post(reverse("manager:staff_password", args=[owner.pk]), {"password": "Yangi-Ega-Parol-2026"})
    assert owner_client.get(reverse("manager:dashboard")).status_code == 200


def test_staff_list_shows_members(owner_client, manager_user, admin_member):
    content = owner_client.get(reverse("manager:staff")).content.decode()
    assert "menejer" in content and "adm" in content and "111" in content


# --- Biznes sozlamalari ------------------------------------------------------------------------------


def _settings_data(**extra):
    obj = BusinessSettings.objects.get(pk=1)
    data = {
        "default_markup_percent": "25,5", "price_rounding": "1 000", "photo_retention_days": "30", "quote_valid_days": "7",
        "advance_threshold": "50 000 000", "advance_percent_low": "30", "advance_percent_high": "50",
        "cancellation_commission_percent": "20", "return_commission_percent": "20",
        "return_commission_base": "goods_total",
        "manager_error_return_commission_percent": "0", "return_period_days": "3",
        "lead_time_min_days": "5", "lead_time_max_days": "21",
        "stock_lead_time_min_days": "1", "stock_lead_time_max_days": "3",
        "reminders_enabled": "on", "reminder_from_hour": "9", "reminder_to_hour": "20", "reminder_new_minutes": "30",
        "reminder_review_hours": "4", "reminder_repeat_hours": "3", "reminder_quote_days": "2",
        "reminder_expiry_enabled": "on",
        "contact_phone": "+998 90 123 45 67", "telegram_username": "@autozapchast_uz", "instagram_username": "",
        "working_hours_uz": "Du–Ju 9:00–18:00", "working_hours_uz_cyrl": "", "working_hours_ru": "",
        "working_hours_en": "",
        "payment_instructions_uz": "Karta: 8600 ...", "payment_instructions_uz_cyrl": "",
        "payment_instructions_ru": "", "payment_instructions_en": "",
    }
    assert obj  # yozuv mavjud (migratsiya yaratadi)
    data.update(extra)
    return data


def test_settings_access(client, owner, admin_member, manager_user):
    url = reverse("manager:settings")
    for user in (manager_user, admin_member, owner):
        client.force_login(user)
        assert client.get(url).status_code == 200
    client.force_login(manager_user)
    assert client.post(url, _settings_data()).status_code == 302


def test_settings_save_updates_and_clears_cache(client, admin_member):
    client.force_login(admin_member)
    BusinessSettings.get()  # keshga tushadi
    response = client.post(reverse("manager:settings"), _settings_data())
    assert response.status_code == 302
    settings = BusinessSettings.get()
    assert settings.default_markup_percent == Decimal("25.5")
    assert settings.price_rounding == 1000 and settings.advance_threshold == 50_000_000
    assert settings.telegram_username == "autozapchast_uz"
    assert settings.payment_instructions_uz == "Karta: 8600 ..."
    assert not settings.threshold_includes_delivery and not settings.sms_notifications_enabled


def test_settings_return_commission_base(client, owner):
    client.force_login(owner)
    client.post(reverse("manager:settings"), _settings_data(return_commission_base="item"))
    assert BusinessSettings.get().return_commission_base == "item"
    response = client.post(reverse("manager:settings"), _settings_data(return_commission_base="bogus"))
    assert response.status_code == 200 and "return_commission_base" in response.context["form"].errors
    assert BusinessSettings.get().return_commission_base == "item"


def test_settings_accept_full_social_links(client, owner):
    client.force_login(owner)
    response = client.post(reverse("manager:settings"), _settings_data(
        telegram_username="https://t.me/autozapchast_uz",
        instagram_username="https://www.instagram.com/autozapchast.uz/?igsh=" + "x" * 60,
    ))
    assert response.status_code == 302
    obj = BusinessSettings.objects.get(pk=1)
    assert (obj.telegram_username, obj.instagram_username) == ("autozapchast_uz", "autozapchast.uz")


def test_settings_include_photo_retention_and_auto_rates(client, owner):
    """Avval faqat alohida admin panelda edi: endi hamma sozlama shu sahifada."""
    client.force_login(owner)
    client.post(reverse("manager:settings"), _settings_data(photo_retention_days="45", auto_currency_rates="on"))
    obj = BusinessSettings.objects.get(pk=1)
    assert obj.photo_retention_days == 45 and obj.auto_currency_rates


@pytest.mark.parametrize("extra,field", [
    ({"advance_percent_low": "60", "advance_percent_high": "50"}, "advance_percent_high"),
    ({"lead_time_min_days": "30", "lead_time_max_days": "10"}, "lead_time_max_days"),
    ({"reminder_from_hour": "20", "reminder_to_hour": "9"}, "reminder_to_hour"),
    ({"default_markup_percent": "-5"}, "default_markup_percent"),
    ({"price_rounding": "0"}, "price_rounding"),
    ({"advance_percent_low": "120"}, "advance_percent_low"),
])
def test_settings_validation(client, owner, extra, field):
    client.force_login(owner)
    before = BusinessSettings.objects.get(pk=1)
    response = client.post(reverse("manager:settings"), _settings_data(**extra))
    assert response.status_code == 200
    assert field in response.context["form"].errors
    after = BusinessSettings.objects.get(pk=1)
    assert after.default_markup_percent == before.default_markup_percent
    assert after.advance_percent_low == before.advance_percent_low


def test_default_markup_prefills_quote_form(client, manager_user, admin_member, inquiry):
    import re

    client.force_login(admin_member)
    client.post(reverse("manager:settings"), _settings_data(default_markup_percent="17"))
    client.force_login(manager_user)
    content = client.get(reverse("manager:inquiry", args=[inquiry.pk])).content.decode()
    # Menejer har bir variantda ustamani o'zi o'zgartira oladi — maydon tahrirlanadigan va standart bilan to'ldirilgan
    field = re.search(r'<input[^>]*name="q\d+-markup_percent"[^>]*>', content).group(0)
    assert 'value="17' in field and "readonly" not in field and "disabled" not in field


def test_admins_group_exists():
    assert Group.objects.filter(name=ADMIN_GROUP_NAME).exists()
