"""Native ilova loyihalari (mobile/) — scripts/configure-native.mjs natijasi joyida ekanini tekshiradi.

Fayllar `npm run native` bilan yaratiladi; bu testlar ular unutilmagani va asosiy xavfsizlik/UX sozlamalari
(HTTP xatoda offline sahifa chiqmasligi, zaxira nusxa o'chirilgani, iOS ruxsat matnlari) saqlanganini kafolatlaydi.
"""

import plistlib

import pytest
from django.conf import settings

MOBILE = settings.REPO_DIR / "mobile"
FLAVORS = {"customer": "uz/autozapchast/app", "manager": "uz/autozapchast/manager"}
IOS_LANGS = ["en", "uz", "uz-Cyrl", "ru"]


def read(path):
    return path.read_text(encoding="utf-8")


@pytest.mark.parametrize("flavor", FLAVORS)
def test_android_main_activity_ignores_http_errors(flavor):
    src = read(MOBILE / flavor / "android/app/src/main/java" / FLAVORS[flavor] / "MainActivity.java")
    assert "bridge.setWebViewClient(new AppWebViewClient(bridge))" in src
    # HTTP 4xx/5xx: Capacitor tinglovchilari chaqiriladi, lekin errorPath ochilmaydi
    http = src.split("public void onReceivedHttpError", 1)[1].split("@Override", 1)[0]
    assert "new SubFrameRequest(request)" in http
    assert "loadUrl" not in http
    # Tarmoq xatosi: offline sahifa + muvaffaqiyatsiz manzil (#...) — "Qayta urinish" uchun
    err = src.split("public void onReceivedError", 1)[1].split("static boolean", 1)[0]
    assert "request.isForMainFrame()" in err
    assert 'errorUrl + "#" + Uri.encode(failed)' in err
    assert "return false;" in src.split("public boolean isForMainFrame()", 1)[1].split("}", 1)[0]


@pytest.mark.parametrize("flavor", FLAVORS)
def test_android_backup_disabled(flavor):
    res = MOBILE / flavor / "android/app/src/main"
    manifest = read(res / "AndroidManifest.xml")
    assert 'android:allowBackup="false"' in manifest
    assert 'android:allowBackup="true"' not in manifest
    assert 'android:dataExtractionRules="@xml/data_extraction_rules"' in manifest
    assert 'android:fullBackupContent="@xml/backup_rules"' in manifest
    rules = read(res / "res/xml/data_extraction_rules.xml")
    for section in ("cloud-backup", "device-transfer"):
        body = rules.split(f"<{section}>", 1)[1].split(f"</{section}>", 1)[0]
        # WebView cookie'lari (app_webview — "root" domeni) va sharedpref zaxiraga kirmaydi
        assert '<exclude domain="root" path="." />' in body
        assert '<exclude domain="sharedpref" path="." />' in body
    assert '<exclude domain="root" path="." />' in read(res / "res/xml/backup_rules.xml")


@pytest.mark.parametrize("flavor", FLAVORS)
def test_ios_permission_texts_localized(flavor):
    app = MOBILE / flavor / "ios/App/App"
    with open(app / "Info.plist", "rb") as fh:
        info = plistlib.load(fh)
    assert info["CFBundleDevelopmentRegion"] in ("en", "$(DEVELOPMENT_LANGUAGE)")
    for key in ("NSCameraUsageDescription", "NSPhotoLibraryUsageDescription"):
        assert info[key].isascii(), "Info.plist da asosiy (inglizcha) matn bo'lishi kerak"
    pbx = read(MOBILE / flavor / "ios/App/App.xcodeproj/project.pbxproj")
    assert "InfoPlist.strings in Resources" in pbx
    for lang in IOS_LANGS:
        strings = read(app / f"{lang}.lproj" / "InfoPlist.strings")
        assert '"NSCameraUsageDescription" = "' in strings
        assert '"NSPhotoLibraryUsageDescription" = "' in strings
        assert f"{lang}.lproj/InfoPlist.strings" in pbx
    assert "Камера" in read(app / "ru.lproj" / "InfoPlist.strings")


@pytest.mark.parametrize("flavor", FLAVORS)
def test_error_page_retries_failed_url(flavor):
    html = read(MOBILE / flavor / "www" / "error.html")
    assert html == read(MOBILE / "shared/www/error.html").replace(
        "__START_URL__", "https://autozapchast.uz" + ("/" if flavor == "customer" else "/manager/")
    ).replace("__COLOR__", "#111827" if flavor == "customer" else "#0f2a4a"), "npm run www ishga tushirilmagan"
    assert "window.location.hash" in html
    assert "window.history.back()" in html


def test_npm_check_script_exists():
    import json

    pkg = json.loads(read(MOBILE / "package.json"))
    script = pkg["scripts"]["check"].split()[-1]
    assert (MOBILE / script).is_file()
