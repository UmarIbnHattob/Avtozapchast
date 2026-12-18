"""Saytdan yuklab olinadigan Android ilovalar (APK): model tekshiruvlari, saqlash joyi, yuklab olish sahifalari,
menejer ilovasi faqat xodimlarga, admin huquqlari, sitemap va havolalar."""

import hashlib
import io
import os
import re
import zipfile
from pathlib import Path

import pytest
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.mobile import views as mobile_views
from apps.mobile.models import APK_CONTENT_TYPE, AppRelease, published_release_exists

APP_UA = "Mozilla/5.0 (Linux; Android 15; Pixel 7) AppleWebKit/537.36 Chrome/140.0 Mobile Safari/537.36 AutozapchastApp/1.0 (customer)"
ANDROID_UA = "Mozilla/5.0 (Linux; Android 15; Pixel 7) AppleWebKit/537.36 Chrome/140.0 Mobile Safari/537.36"
IPHONE_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1"
REPO = Path(settings.BASE_DIR).parent


def apk_bytes(extra: bytes = b"", manifest: bool = True) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        if manifest:
            archive.writestr("AndroidManifest.xml", b"\x03\x00\x08\x00binary-xml")
        archive.writestr("classes.dex", b"dex\n035\x00" + extra)
        archive.writestr("resources.arsc", os.urandom(64))
    return buf.getvalue()


def upload(content: bytes | None = None, name: str = "app-release.apk") -> SimpleUploadedFile:
    return SimpleUploadedFile(name, apk_bytes() if content is None else content, content_type=APK_CONTENT_TYPE)


def make_release(app="customer", code=1, version="1.0.0", published=True, content=None, **extra) -> AppRelease:
    release = AppRelease(
        app=app, version_name=version, version_code=code, apk=upload(content), is_published=published, **extra
    )
    release.full_clean()
    release.save()
    return release


def errors_of(release: AppRelease) -> dict:
    with pytest.raises(ValidationError) as exc:
        release.full_clean()
    return exc.value.message_dict


# --- Model: tekshiruvlar ----------------------------------------------------------------------


@pytest.mark.django_db
def test_checksum_size_and_public_storage():
    content = apk_bytes()
    release = make_release(content=content, version="1.2.0", code=7)
    assert release.sha256 == hashlib.sha256(content).hexdigest()
    assert release.size == len(content)
    # Mijoz ilovasi — ochiq media, tarkibiy xeshli nom
    assert release.apk.name == f"apps/autozapchast-1.2.0-{release.sha256[:16]}.apk"
    assert Path(settings.MEDIA_ROOT, release.apk.name).read_bytes() == content
    assert release.apk.url == f"{settings.MEDIA_URL}{release.apk.name}"
    assert release.published_at is not None
    assert release.download_filename == "autozapchast-1.2.0.apk"
    assert str(release) == "Customer app 1.2.0 (7)" or "1.2.0 (7)" in str(release)


@pytest.mark.django_db
def test_manager_apk_goes_to_private_storage():
    from django.core.files.storage import storages

    release = make_release(app="manager", code=3, version="1.0.1")
    assert release.apk.name.startswith("manager-apps/az-menejer-1.0.1-")
    private_root = Path(storages["private"].location)
    assert (private_root / release.apk.name).exists()
    assert not Path(settings.MEDIA_ROOT, release.apk.name).exists()
    with pytest.raises(ValueError):
        release.apk.url  # noqa: B018 — yopiq faylning ochiq manzili yo'q


@pytest.mark.django_db
def test_rejects_file_without_zip_magic():
    release = AppRelease(app="customer", version_name="1.0.0", version_code=1, apk=upload(b"MZ\x90\x00 not an apk"))
    assert "apk" in errors_of(release)


@pytest.mark.django_db
def test_rejects_zip_without_manifest():
    release = AppRelease(app="customer", version_name="1.0.0", version_code=1, apk=upload(apk_bytes(manifest=False)))
    assert "apk" in errors_of(release)


@pytest.mark.django_db
def test_rejects_wrong_extension():
    release = AppRelease(app="customer", version_name="1.0.0", version_code=1, apk=upload(name="app-release.zip"))
    assert "apk" in errors_of(release)


@pytest.mark.django_db
def test_rejects_too_big_file(settings):
    settings.MOBILE_APK_MAX_MB = 1
    big = apk_bytes(extra=os.urandom(1024 * 1024 + 10))  # siqilmaydigan ma'lumot — fayl 1 MB dan katta
    release = AppRelease(app="customer", version_name="1.0.0", version_code=1, apk=upload(big))
    errors = errors_of(release)
    assert "apk" in errors
    settings.MOBILE_APK_MAX_MB = 150
    AppRelease(app="customer", version_name="1.0.0", version_code=1, apk=upload(big)).full_clean()


@pytest.mark.django_db
def test_rejects_bad_version_name():
    release = AppRelease(app="customer", version_name="1.0 beta/../x", version_code=1, apk=upload())
    assert "version_name" in errors_of(release)


@pytest.mark.django_db
def test_version_code_must_grow_over_published():
    make_release(code=5, version="1.0.5")
    same = AppRelease(app="customer", version_name="1.0.6", version_code=5, apk=upload())
    assert "version_code" in errors_of(same) or "__all__" in errors_of(same)
    lower = AppRelease(app="customer", version_name="1.0.4", version_code=4, apk=upload())
    assert "version_code" in errors_of(lower)
    # Boshqa ilova o'z raqamlariga ega
    make_release(app="manager", code=1, version="1.0.0")
    # Kattasi — qabul qilinadi
    make_release(code=6, version="1.0.6", published=False)


@pytest.mark.django_db
def test_publishing_older_release_is_rejected():
    make_release(code=5, version="1.0.5")
    draft = make_release(code=6, version="1.0.6", published=False)
    make_release(code=7, version="1.0.7")
    draft.is_published = True
    assert "version_code" in errors_of(draft)
    # Tahrirlash (e'lon qilingan eski versiyaning izohi) — tekshiruv qayta ishlamaydi
    old = AppRelease.objects.get(version_code=5)
    old.notes = "Tuzatishlar"
    old.full_clean()


@pytest.mark.django_db
def test_rejects_duplicate_file():
    content = apk_bytes()
    make_release(code=1, version="1.0.0", content=content)
    again = AppRelease(app="customer", version_name="1.0.1", version_code=2, apk=upload(content))
    assert "apk" in errors_of(again)


@pytest.mark.django_db
def test_delete_removes_file():
    release = make_release()
    path = Path(settings.MEDIA_ROOT, release.apk.name)
    assert path.exists()
    release.delete()
    assert not path.exists()


@pytest.mark.django_db
def test_published_release_cache_is_invalidated():
    assert published_release_exists() is False
    release = make_release(published=False)
    assert published_release_exists() is False
    release.is_published = True
    release.save()
    assert published_release_exists() is True
    release.delete()
    assert published_release_exists() is False


# --- Mijoz sahifasi va yuklab olish -------------------------------------------------------------


@pytest.mark.django_db
def test_app_page_without_release_shows_coming_soon(client):
    resp = client.get(reverse("mobile:app"))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert 'id="app-release-title"' in html and "empty-state" in html
    assert reverse("mobile:app_download") not in html
    assert 'id="iphone"' in html
    # Yuklab olish — sahifaga qaytaradi
    resp = client.get(reverse("mobile:app_download"))
    assert resp.status_code == 302 and resp["Location"] == reverse("mobile:app")


@pytest.mark.django_db
def test_unpublished_release_is_not_offered(client):
    make_release(published=False)
    resp = client.get(reverse("mobile:app"))
    assert reverse("mobile:app_download") not in resp.content.decode()
    assert client.get(reverse("mobile:app_download")).status_code == 302


@pytest.mark.django_db
def test_app_page_with_release(client):
    make_release(code=1, version="1.0.0")
    latest = make_release(code=2, version="1.1.0", notes="Yangi kamera tugmasi")
    resp = client.get(reverse("mobile:app"), HTTP_USER_AGENT=ANDROID_UA)
    html = resp.content.decode()
    assert resp.status_code == 200
    assert f'href="{reverse("mobile:app_download")}"' in html
    assert "1.1.0" in html and latest.sha256 in html and f"{latest.size_mb}" in html
    assert "Yangi kamera tugmasi" in html
    assert "data-no-install-banner" in html
    assert "User-Agent" in resp["Vary"]


@pytest.mark.django_db
def test_native_app_hides_download_button(client):
    make_release()
    html = client.get(reverse("mobile:app"), HTTP_USER_AGENT=APP_UA).content.decode()
    assert f'href="{reverse("mobile:app_download")}"' not in html
    assert "banner-info" in html


@pytest.mark.django_db
def test_iphone_gets_pointer_to_home_screen_steps(client):
    make_release()
    html = client.get(reverse("mobile:app"), HTTP_USER_AGENT=IPHONE_UA).content.decode()
    assert 'href="#iphone"' in html


@pytest.mark.django_db
def test_download_streams_apk_with_headers_and_counts(client):
    content = apk_bytes()
    release = make_release(code=3, version="1.2.0", content=content)
    resp = client.get(reverse("mobile:app_download"))
    assert resp.status_code == 200
    assert resp["Content-Type"] == "application/vnd.android.package-archive"
    assert resp["Content-Disposition"] == 'attachment; filename="autozapchast-1.2.0.apk"'
    assert resp["X-Content-Type-Options"] == "nosniff"
    assert int(resp["Content-Length"]) == len(content)
    assert b"".join(resp.streaming_content) == content
    release.refresh_from_db()
    assert release.download_count == 1
    # HEAD hisoblanmaydi
    assert client.head(reverse("mobile:app_download")).status_code == 200
    release.refresh_from_db()
    assert release.download_count == 1


@pytest.mark.django_db
def test_download_gives_latest_published(client):
    make_release(code=1, version="1.0.0")
    make_release(code=2, version="1.1.0")
    make_release(code=3, version="1.2.0", published=False)
    resp = client.get(reverse("mobile:app_download"))
    assert resp["Content-Disposition"] == 'attachment; filename="autozapchast-1.1.0.apk"'


@pytest.mark.django_db
def test_customer_download_never_serves_manager_apk(client):
    make_release(app="manager", code=1)
    assert client.get(reverse("mobile:app_download")).status_code == 302


# --- Menejer ilovasi: faqat xodimlarga -----------------------------------------------------------


@pytest.mark.django_db
def test_manager_app_requires_staff(client, django_user_model):
    make_release(app="manager", code=1, version="1.0.0")
    for name in ("manager:app", "manager:app_download"):
        resp = client.get(reverse(name))
        assert resp.status_code == 302 and reverse("manager:login") in resp["Location"]
    outsider = django_user_model.objects.create_user(username="mijoz", password="Parol-12345", role="manager")
    outsider.is_staff = False
    django_user_model.objects.filter(pk=outsider.pk).update(is_staff=False)
    client.force_login(outsider)
    for name in ("manager:app", "manager:app_download"):
        assert client.get(reverse(name)).status_code in (302, 403)


@pytest.mark.django_db
def test_manager_app_page_and_download_for_staff(client, manager_user):
    content = apk_bytes()
    release = make_release(app="manager", code=4, version="1.3.0", content=content)
    client.force_login(manager_user)
    html = client.get(reverse("manager:app")).content.decode()
    assert f'href="{reverse("manager:app_download")}"' in html and "1.3.0" in html
    resp = client.get(reverse("manager:app_download"))
    assert resp.status_code == 200
    assert resp["Content-Type"] == APK_CONTENT_TYPE
    assert resp["Content-Disposition"] == 'attachment; filename="az-menejer-1.3.0.apk"'
    assert resp["Cache-Control"] == "private, no-store"
    assert b"".join(resp.streaming_content) == content
    release.refresh_from_db()
    assert release.download_count == 1


@pytest.mark.django_db
def test_manager_app_page_without_release(client, manager_user):
    make_release(app="customer")  # mijoz ilovasi menejer sahifasida ko'rinmaydi
    client.force_login(manager_user)
    html = client.get(reverse("manager:app")).content.decode()
    assert "empty-state" in html and reverse("manager:app_download") not in html
    assert client.get(reverse("manager:app_download")).status_code == 302


@pytest.mark.django_db
def test_manager_more_menu_links_app_page(client, manager_user):
    client.force_login(manager_user)
    assert reverse("manager:app") in client.get(reverse("manager:more")).content.decode()


# --- Admin huquqlari ------------------------------------------------------------------------------


@pytest.mark.django_db
def test_admin_group_can_add_but_manager_cannot(client, manager_user, django_user_model):
    add_url = reverse("admin:mobile_apprelease_add")
    client.force_login(manager_user)
    assert client.get(add_url).status_code in (302, 403)
    assert not manager_user.has_perm("mobile.add_apprelease")

    admin = django_user_model.objects.create_user(username="admin2", password="Parol-12345", role="admin", is_staff=True)
    admin = django_user_model.objects.get(pk=admin.pk)
    assert admin.has_perm("mobile.add_apprelease") and admin.has_perm("mobile.change_apprelease")
    assert not admin.has_perm("mobile.delete_apprelease")
    client.force_login(admin)
    resp = client.get(add_url)
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "data-apk-upload" in html and "apk_upload_admin.js" in html

    content = apk_bytes()
    resp = client.post(add_url, {
        "app": "customer", "version_name": "2.0.0", "version_code": "20", "apk": upload(content),
        "notes_uz": "Birinchi versiya", "is_published": "on", "_save": "1",
    })
    assert resp.status_code == 302, resp.content.decode()[:2000]
    release = AppRelease.objects.get(version_code=20)
    assert release.sha256 == hashlib.sha256(content).hexdigest() and release.is_published
    # Tahrirlash sahifasida nazorat summasi ko'rinadi, fayl va raqamlar o'zgartirilmaydi
    html = client.get(reverse("admin:mobile_apprelease_change", args=[release.pk])).content.decode()
    assert release.sha256 in html
    assert 'name="version_code"' not in html and 'name="apk"' not in html
    # Admin o'chira olmaydi
    assert client.get(reverse("admin:mobile_apprelease_delete", args=[release.pk])).status_code == 403


@pytest.mark.django_db
def test_admin_upload_rejects_bad_file(client, admin_user_obj):
    client.force_login(admin_user_obj)
    resp = client.post(reverse("admin:mobile_apprelease_add"), {
        "app": "customer", "version_name": "1.0.0", "version_code": "1",
        "apk": upload(b"<html>not an apk</html>"), "_save": "1",
    })
    assert resp.status_code == 200
    assert AppRelease.objects.count() == 0


@pytest.mark.django_db
def test_owner_can_delete(client, django_user_model):
    release = make_release()
    owner = django_user_model.objects.create_user(username="ega", password="Parol-12345", role="owner")
    client.force_login(owner)
    resp = client.post(reverse("admin:mobile_apprelease_delete", args=[release.pk]), {"post": "yes"})
    assert resp.status_code == 302
    assert not AppRelease.objects.exists()


# --- Havolalar, sitemap, sozlamalar -------------------------------------------------------------


@pytest.mark.django_db
def test_sitemap_and_robots(client):
    xml = client.get("/sitemap.xml").content.decode()
    assert "https://testserver/ilova/" in xml or "/ilova/</loc>" in xml
    robots = client.get("/robots.txt").content.decode()
    assert "Disallow: /ilova/yuklab-olish/" in robots


@pytest.mark.django_db
def test_footer_link_and_android_banner(client):
    html = client.get(reverse("pages:home")).content.decode()
    assert f'href="{reverse("mobile:app")}"' in html
    assert "data-android-apk" not in html  # e'lon qilingan APK yo'q — bannerda havola yo'q
    make_release()
    html = client.get(reverse("pages:home")).content.decode()
    assert "data-android-apk" in html and re.search(r'id="pwa-install-banner"[^>]*data-apk', html)
    # Native ilova ichida footerdagi havola ham, banner ham yo'q
    html = client.get(reverse("pages:home"), HTTP_USER_AGENT=APP_UA).content.decode()
    assert f'href="{reverse("mobile:app")}"' not in html and "pwa-install-banner" not in html


def test_min_android_version_matches_native_projects():
    for flavor in ("customer", "manager"):
        gradle = (REPO / "mobile" / flavor / "android" / "variables.gradle").read_text()
        assert re.search(r"minSdkVersion = (\d+)", gradle).group(1) == str(mobile_views.ANDROID_MIN_SDK)
    assert mobile_views.ANDROID_MIN_SDK == 26 and mobile_views.ANDROID_MIN_VERSION == "8.0"


def test_admin_group_permissions_include_app_release():
    from apps.accounts.roles import admin_permission_codenames

    codes = set(admin_permission_codenames())
    assert ("mobile", "add_apprelease") in codes and ("mobile", "change_apprelease") in codes
    assert ("mobile", "delete_apprelease") not in codes


def test_caddy_and_upload_limits():
    caddy = (REPO / "docker" / "caddy" / "site.caddy").read_text()
    limit = int(re.search(r"request_body \{\s*max_size (\d+)MB", caddy).group(1))
    assert limit > settings.MOBILE_APK_MAX_MB  # admin'da 150 MB APK yuklash Caddy'dan o'tadi
    assert "application/vnd.android.package-archive" in caddy
    # Katta yuklama xotiraga olinmaydi (vaqtinchalik fayl) — Django'ning o'zida fayl hajmi cheklovi yo'q
    assert settings.FILE_UPLOAD_MAX_MEMORY_SIZE <= 10 * 1024 * 1024
