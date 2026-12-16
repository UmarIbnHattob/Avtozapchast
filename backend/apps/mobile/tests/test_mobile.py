"""PWA (manifest, service worker, offline sahifa), .well-known fayllari va native ilova UA aniqlash testlari."""

import json
import re

import pytest
from django.conf import settings
from django.contrib.staticfiles import finders
from django.urls import reverse
from django.utils import translation

APP_UA = "Mozilla/5.0 (Linux; Android 15; Pixel 7) AppleWebKit/537.36 Chrome/140.0 Mobile Safari/537.36 AutozapchastApp/1.0 (customer)"
LANGS = [code for code, _ in settings.LANGUAGES]


def _url(name, lang, *args):
    with translation.override(lang):
        return reverse(name, args=args)


def _static_exists(url: str) -> bool:
    assert url.startswith(settings.STATIC_URL)
    return finders.find(url[len(settings.STATIC_URL):]) is not None


# --- Manifest ---------------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("lang", LANGS)
def test_customer_manifest(client, lang):
    resp = client.get(_url("mobile:manifest", lang))
    assert resp.status_code == 200
    assert resp["Content-Type"] == "application/manifest+json"
    data = json.loads(resp.content)
    assert data["id"] == "/"
    assert data["name"] == "Autozapchast"
    assert data["scope"] == "/"
    assert data["start_url"] == _url("pages:home", lang)
    assert data["display"] == "standalone"
    assert data["orientation"] == "any"
    assert data["theme_color"].startswith("#") and data["background_color"].startswith("#")
    assert data["lang"] == {"uz-cyrl": "uz-Cyrl"}.get(lang, lang)
    assert data["description"]
    sizes = {i["sizes"] for i in data["icons"] if i["purpose"] == "any"}
    assert {"192x192", "512x512"} <= sizes
    assert any(i["purpose"] == "maskable" and i["sizes"] == "512x512" for i in data["icons"])
    for icon in data["icons"] + [i for s in data["shortcuts"] for i in s["icons"]]:
        assert _static_exists(icon["src"]), icon["src"]


@pytest.mark.django_db
def test_customer_manifest_is_translated(client):
    uz = json.loads(client.get(_url("mobile:manifest", "uz")).content)
    ru = json.loads(client.get(_url("mobile:manifest", "ru")).content)
    assert ru["start_url"] == "/ru/"
    assert ru["shortcuts"][0]["url"].startswith("/ru/")
    assert uz["shortcuts"][0]["url"] == _url("inquiries:create", "uz")


@pytest.mark.django_db
@pytest.mark.parametrize("lang", LANGS)
def test_manager_manifest(client, lang):
    resp = client.get(_url("mobile:manager_manifest", lang))
    assert resp.status_code == 200
    assert resp["Content-Type"] == "application/manifest+json"
    data = json.loads(resp.content)
    assert data["id"] == "/manager/"
    assert data["name"] == "Autozapchast Menejer"
    start = _url("manager:dashboard", lang)
    assert data["start_url"] == start
    assert data["scope"] == start
    for icon in data["icons"]:
        assert "manager-" in icon["src"]
        assert _static_exists(icon["src"]), icon["src"]


def test_manager_manifest_needs_no_login(client, db):
    # Manifest ochiq bo'lishi shart (brauzer cookie'siz so'raydi)
    assert client.get(_url("mobile:manager_manifest", "uz")).status_code == 200


@pytest.mark.django_db
def test_base_templates_link_manifests(client, manager_user):
    html = client.get(reverse("pages:home")).content.decode()
    assert f'rel="manifest" href="{reverse("mobile:manifest")}"' in html
    assert 'name="theme-color"' in html
    assert 'rel="apple-touch-icon"' in html
    assert "apple-mobile-web-app-capable" in html
    assert "viewport-fit=cover" in html
    assert 'data-sw="/sw.js"' in html
    client.force_login(manager_user)
    html = client.get(reverse("manager:dashboard")).content.decode()
    assert f'rel="manifest" href="{reverse("mobile:manager_manifest")}"' in html
    assert "manager-apple-touch-icon.png" in html
    assert 'data-sw="/sw.js"' in html


def test_icon_files_exist():
    for name in ("favicon.ico", "favicon.svg", "apple-touch-icon.png", "manager-apple-touch-icon.png", "icon-1024.png"):
        assert finders.find(f"img/icons/{name}"), name


# --- Service worker ---------------------------------------------------------------------


@pytest.mark.django_db
def test_service_worker_headers(client):
    resp = client.get("/sw.js")
    assert resp.status_code == 200
    assert resp["Content-Type"].startswith("application/javascript")
    assert resp["Service-Worker-Allowed"] == "/"
    assert "no-cache" in resp["Cache-Control"]


def _sw_constant(body: str, name: str):
    m = re.search(rf"const {name} = (.+?);\n", body)
    assert m, name
    return json.loads(m.group(1))


@pytest.mark.django_db
def test_service_worker_precaches_only_public_files(client):
    body = client.get("/sw.js").content.decode()
    precache = _sw_constant(body, "PRECACHE")
    offline = _sw_constant(body, "OFFLINE_URLS")
    assert precache and all(u.startswith(settings.STATIC_URL) for u in precache)
    for u in precache:
        assert _static_exists(u), u
    assert offline == {lang: _url("mobile:offline", lang) for lang in LANGS}
    cached = precache + list(offline.values())
    private = re.compile(r"/(manager|sorov|buyurtma|kabinet|garaj|kirish|admin|media)/")
    assert not [u for u in cached if private.search(u)]
    # HTML navigatsiyalar keshga yozilmaydi, POST va HTMX so'rovlariga SW aralashmaydi
    assert 'request.method !== "GET"' in body
    assert "HX-Request" in body
    assert "cache.put" in body and body.count("cache.put") == 1  # faqat statik (stale-while-revalidate)
    assert "skipWaiting" in body and "caches.delete" in body


@pytest.mark.django_db
def test_service_worker_version_changes_with_revision(client, settings):
    v1 = _sw_constant(client.get("/sw.js").content.decode(), "VERSION")
    settings.MOBILE_SW_REVISION = settings.MOBILE_SW_REVISION + 1
    v2 = _sw_constant(client.get("/sw.js").content.decode(), "VERSION")
    assert v1 != v2


# --- Offline sahifa ---------------------------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    "lang,text",
    [("uz", "Internet aloqasi yo‘q"), ("uz-cyrl", "Интернет алоқаси йўқ"), ("ru", "Нет подключения к интернету"), ("en", "No internet connection")],
)
def test_offline_page_languages(client, lang, text):
    resp = client.get(_url("mobile:offline", lang))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert text in html
    assert "csrfmiddlewaretoken" not in html  # keshlanadigan sahifada shaxsiy ma'lumot yo'q
    assert "Set-Cookie" not in str(resp.cookies) or not resp.cookies


# --- .well-known ------------------------------------------------------------------------


def test_assetlinks_empty_without_fingerprints(client, settings):
    settings.MOBILE_ANDROID_SHA256_FINGERPRINTS = []
    resp = client.get("/.well-known/assetlinks.json")
    assert resp.status_code == 200
    assert resp["Content-Type"] == "application/json"
    assert json.loads(resp.content) == []


def test_assetlinks_with_fingerprints(client, settings):
    fp = "AA:BB:CC:DD:EE:FF:00:11:22:33:44:55:66:77:88:99:AA:BB:CC:DD:EE:FF:00:11:22:33:44:55:66:77:88:99"
    settings.MOBILE_ANDROID_SHA256_FINGERPRINTS = [fp]
    data = json.loads(client.get("/.well-known/assetlinks.json").content)
    packages = {d["target"]["package_name"] for d in data}
    assert packages == {"uz.autozapchast.app", "uz.autozapchast.manager"}
    assert all(d["target"]["sha256_cert_fingerprints"] == [fp] for d in data)
    assert all(d["relation"] == ["delegate_permission/common.handle_all_urls"] for d in data)


def test_apple_app_site_association(client, settings):
    settings.MOBILE_APPLE_TEAM_ID = "ABCDE12345"
    resp = client.get("/.well-known/apple-app-site-association")
    assert resp.status_code == 200
    assert resp["Content-Type"] == "application/json"
    details = json.loads(resp.content)["applinks"]["details"]
    ids = [d["appIDs"][0] for d in details]
    assert ids == ["ABCDE12345.uz.autozapchast.manager", "ABCDE12345.uz.autozapchast.app"]
    customer = details[1]["components"]
    assert {"/": "/manager/*", "exclude": True} in customer
    assert customer[-1] == {"/": "/*"}


def test_apple_app_site_association_without_team(client, settings):
    settings.MOBILE_APPLE_TEAM_ID = ""
    data = json.loads(client.get("/.well-known/apple-app-site-association").content)
    assert data["applinks"]["details"] == []


def test_favicon_redirect(client):
    resp = client.get("/favicon.ico")
    assert resp.status_code == 302
    assert resp["Location"].endswith("img/icons/favicon.ico")


# --- Native ilova (UA) ------------------------------------------------------------------


@pytest.mark.django_db
def test_install_button_shown_in_browser(client):
    html = client.get(reverse("pages:home")).content.decode()
    assert "data-install-app" in html
    assert 'id="pwa-ios-help"' in html
    assert "in-app" not in html.split("<head>")[0]


@pytest.mark.django_db
def test_install_button_hidden_in_native_app(client):
    html = client.get(reverse("pages:home"), HTTP_USER_AGENT=APP_UA).content.decode()
    assert "data-install-app" not in html
    assert 'id="pwa-install-banner"' not in html
    assert 'class="no-js in-app"' in html


@pytest.mark.django_db
def test_manager_more_page_install_item(client, manager_user):
    client.force_login(manager_user)
    assert "data-install-app" in client.get(reverse("manager:more")).content.decode()
    html = client.get(reverse("manager:more"), HTTP_USER_AGENT=APP_UA).content.decode()
    assert "data-install-app" not in html
    assert 'class="in-app"' in html
