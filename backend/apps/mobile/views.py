"""PWA va native ilova uchun ko'rinishlar.

- `manifest` / `manager_manifest` — Web App Manifest (joriy tilda nom/tavsif, start_url).
- `service_worker` — ildizdagi `/sw.js` (scope "/"): mijoz sayti ham, menejer paneli ham
  (`/manager/`, `/ru/manager/` ... — menejer til prefiksi bilan ham ochiladi, shuning uchun bitta SW).
- `offline` — internet yo'qligida ko'rsatiladigan sahifa (SW oldindan keshlaydi).
- `assetlinks` / `apple_app_site_association` — Android App Links va iOS Universal Links.
- `app_page` / `app_download` — mijoz Android ilovasi (APK) sahifasi `/ilova/` va faylni yuklab olish;
  `manager_app_page` / `manager_app_download` — menejer ilovasi, faqat xodimlarga (fayl yopiq joyda).
"""

import hashlib
import json

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext as _
from django.views.decorators.cache import cache_control, never_cache
from django.views.decorators.http import require_GET, require_safe
from django.views.decorators.vary import vary_on_headers

from apps.manager.permissions import staff_required
from apps.mobile.models import APK_CONTENT_TYPE, AppRelease
from apps.mobile.utils import is_ios_device, is_native_app, normalize_fingerprints
from apps.pages.templatetags.site_tags import bcp47

MANIFEST_CONTENT_TYPE = "application/manifest+json"

CUSTOMER_THEME = "#14213D"  # tokens.css --color-header-bg (ikkala mavzuda bir xil)
CUSTOMER_BACKGROUND = "#0B1426"  # tokens.css --color-bg (qorong'i — standart mavzu)
MANAGER_THEME = "#14213D"  # tokens.css --color-header-bg (menejer yuqori paneli)
MANAGER_BACKGROUND = "#0B1426"  # tokens.css --color-bg

ICON_SIZES = (48, 72, 96, 128, 144, 152, 192, 256, 384, 512)
MASKABLE_SIZES = (192, 512)

# SW oldindan keshlaydigan statik fayllar (faqat ochiq, hamma uchun bir xil fayllar)
PRECACHE_STATIC = (
    # Dizayn tizimi (ikkala panel uchun umumiy)
    "fonts/inter/inter.css",
    "fonts/inter/inter-latin-wght-normal.woff2",
    "fonts/inter/inter-cyrillic-wght-normal.woff2",
    "css/tokens.css",
    "css/components.css",
    "js/ui.js",
    "img/icons.svg",
    # Mijoz sayti
    "css/site.css",
    "js/site.js",
    "js/htmx.min.js",
    "js/pwa.js",
    "img/icons/favicon.svg",
    # Menejer paneli fayllari (manager.css/js) bu yerda yo'q: mijoz ularni bekorga yuklamasin —
    # panel ochilganda fetch paytida o'zi keshlanadi
)


def _icons(prefix: str = "") -> list[dict]:
    icons = [
        {"src": static(f"img/icons/{prefix}icon-{s}.png"), "sizes": f"{s}x{s}", "type": "image/png", "purpose": "any"}
        for s in ICON_SIZES
    ]
    icons += [
        {"src": static(f"img/icons/{prefix}maskable-{s}.png"), "sizes": f"{s}x{s}", "type": "image/png", "purpose": "maskable"}
        for s in MASKABLE_SIZES
    ]
    return icons


def _manifest_response(data: dict) -> HttpResponse:
    resp = HttpResponse(json.dumps(data, ensure_ascii=False, indent=1), content_type=MANIFEST_CONTENT_TYPE)
    resp["Cache-Control"] = "public, max-age=3600"
    return resp


def _shortcut(name: str, url: str, icon_prefix: str = "") -> dict:
    return {
        "name": name,
        "short_name": name,
        "url": url,
        "icons": [{"src": static(f"img/icons/{icon_prefix}icon-96.png"), "sizes": "96x96", "type": "image/png"}],
    }


@require_GET
def manifest(request):
    lang = translation.get_language()
    data = {
        "id": "/",
        "name": "Autozapchast",
        "short_name": "Autozapchast",
        "description": _("Rare spare parts for foreign cars to order"),
        "lang": bcp47(lang),
        "dir": "ltr",
        "start_url": reverse("pages:home"),
        "scope": "/",
        "display": "standalone",
        "orientation": "any",
        "theme_color": CUSTOMER_THEME,
        "background_color": CUSTOMER_BACKGROUND,
        "categories": ["shopping", "business"],
        "prefer_related_applications": False,
        "icons": _icons(),
        "shortcuts": [
            _shortcut(_("Request a part"), reverse("inquiries:create")),
            _shortcut(_("Catalogue"), reverse("catalog:list")),
            _shortcut(_("Order status"), reverse("orders:lookup")),
        ],
    }
    return _manifest_response(data)


@require_GET
def manager_manifest(request):
    lang = translation.get_language()
    start = reverse("manager:dashboard")
    data = {
        "id": "/manager/",
        "name": "Autozapchast Menejer",
        "short_name": "AZ Menejer",
        "description": _("Manager panel"),
        "lang": bcp47(lang),
        "dir": "ltr",
        "start_url": start,
        # Menejer ilovasi faqat o'z panelini qamraydi; tilga qarab /manager/ yoki /ru/manager/ ...
        "scope": start,
        "display": "standalone",
        "orientation": "any",
        "theme_color": MANAGER_THEME,
        "background_color": MANAGER_BACKGROUND,
        "categories": ["business", "productivity"],
        "prefer_related_applications": False,
        "icons": _icons("manager-"),
        "shortcuts": [
            _shortcut(_("Requests"), reverse("manager:inquiry_list"), "manager-"),
            _shortcut(_("Quick add"), reverse("manager:inquiry_add"), "manager-"),
            _shortcut(_("Orders"), reverse("manager:order_list"), "manager-"),
        ],
    }
    return _manifest_response(data)


def offline_urls() -> dict[str, str]:
    urls = {}
    for code, _name in settings.LANGUAGES:
        with translation.override(code):
            urls[code] = reverse("mobile:offline")
    return urls


def sw_context() -> dict:
    precache = [static(p) for p in PRECACHE_STATIC]
    offline = offline_urls()
    no_store = ["/" + code for code, _n in settings.LANGUAGES if code != settings.LANGUAGE_CODE]
    payload = json.dumps([precache, offline, settings.MOBILE_SW_REVISION], sort_keys=True)
    return {
        "version": hashlib.sha256(payload.encode()).hexdigest()[:12],
        "precache_json": json.dumps(precache),
        "offline_json": json.dumps(offline, sort_keys=True),
        "default_lang": json.dumps(settings.LANGUAGE_CODE),
        "lang_prefixes_json": json.dumps([p.lstrip("/") for p in no_store]),
        "static_url": json.dumps(settings.STATIC_URL),
    }


@require_GET
def service_worker(request):
    body = render_to_string("mobile/sw.js", sw_context())
    resp = HttpResponse(body, content_type="application/javascript; charset=utf-8")
    # SW fayli doim yangidan tekshiriladi — yangi versiya darhol topiladi
    resp["Cache-Control"] = "no-cache, max-age=0, must-revalidate"
    resp["Service-Worker-Allowed"] = "/"
    return resp


@require_GET
@cache_control(public=True, max_age=3600)
def offline(request):
    return render(request, "mobile/offline.html")


@require_GET
def favicon(request):
    return redirect(static("img/icons/favicon.ico"), permanent=False)


@require_GET
@never_cache
def assetlinks(request):
    """Android App Links: https://developer.android.com/training/app-links/verify-android-applinks"""
    data = []
    fingerprints = normalize_fingerprints(settings.MOBILE_ANDROID_SHA256_FINGERPRINTS)
    for package in (settings.MOBILE_ANDROID_PACKAGE, settings.MOBILE_ANDROID_MANAGER_PACKAGE):
        if not package or not fingerprints:
            continue
        data.append(
            {
                "relation": ["delegate_permission/common.handle_all_urls"],
                "target": {"namespace": "android_app", "package_name": package, "sha256_cert_fingerprints": fingerprints},
            }
        )
    return JsonResponse(data, safe=False)


@require_GET
@never_cache
def apple_app_site_association(request):
    """iOS Universal Links: fayl kengaytmasiz, application/json bilan beriladi."""
    team = settings.MOBILE_APPLE_TEAM_ID
    details = []
    if team:
        # Menejer ilovasi faqat menejer paneli manzillarini oladi, mijoz ilovasi — qolganini
        manager_paths = ["/manager/*"] + [f"/{code}/manager/*" for code, _n in settings.LANGUAGES]
        admin_paths = ["/admin/*"] + [f"/{code}/admin/*" for code, _n in settings.LANGUAGES]
        details.append(
            {
                "appIDs": [f"{team}.{settings.MOBILE_IOS_MANAGER_BUNDLE_ID}"],
                "components": [{"/": p} for p in manager_paths],
            }
        )
        details.append(
            {
                "appIDs": [f"{team}.{settings.MOBILE_IOS_BUNDLE_ID}"],
                "components": [{"/": p, "exclude": True} for p in manager_paths]
                + [{"/": p, "exclude": True} for p in admin_paths]
                + [{"/": "/*"}],
            }
        )
    return JsonResponse({"applinks": {"details": details}, "webcredentials": {"apps": [d["appIDs"][0] for d in details]}})


# --- Android ilova (APK) — do'konlarsiz, saytdan yuklab olish ---------------------------------------------------------

# mobile/*/android/variables.gradle → minSdkVersion = 26 (Android 8.0); testda tekshiriladi
ANDROID_MIN_SDK = 26
ANDROID_MIN_VERSION = "8.0"


def _release_context(request, app):
    return {
        "release": AppRelease.objects.latest_for(app),
        "in_app": is_native_app(request),
        "is_ios": is_ios_device(request),
        "android_min_version": ANDROID_MIN_VERSION,
    }


def _apk_response(release: AppRelease, private: bool):
    """APK faylini oqim bilan beradi (150 MB xotiraga olinmaydi). Nom — `autozapchast-1.2.0.apk`."""
    file = release.apk
    if not file or not file.name:
        raise Http404
    try:
        handle = file.storage.open(file.name, "rb")
    except (OSError, ValueError):
        raise Http404 from None
    response = FileResponse(
        handle, content_type=APK_CONTENT_TYPE, as_attachment=True, filename=release.download_filename
    )
    response["X-Content-Type-Options"] = "nosniff"
    # Manzil doim oxirgi versiyaga olib boradi — eski versiya keshdan berilmasin
    response["Cache-Control"] = "private, no-store" if private else "no-cache"
    return response


@require_GET
@vary_on_headers("User-Agent")
def app_page(request):
    """Mijoz Android ilovasi: yuklab olish tugmasi, o'rnatish qo'llanmasi, iPhone uchun "Bosh ekranga qo'shish"."""
    return render(request, "mobile/app.html", _release_context(request, AppRelease.App.CUSTOMER))


@require_safe
def app_download(request):
    release = AppRelease.objects.latest_for(AppRelease.App.CUSTOMER)
    if release is None:
        return redirect("mobile:app")
    response = _apk_response(release, private=False)
    if request.method == "GET":
        release.count_download()
    return response


@staff_required
@require_GET
def manager_app_page(request):
    context = _release_context(request, AppRelease.App.MANAGER)
    context["nav"] = "more"
    return render(request, "manager/app.html", context)


@staff_required
@require_safe
def manager_app_download(request):
    release = AppRelease.objects.latest_for(AppRelease.App.MANAGER)
    if release is None:
        return redirect("manager:app")
    response = _apk_response(release, private=True)
    if request.method == "GET":
        release.count_download()
    return response
