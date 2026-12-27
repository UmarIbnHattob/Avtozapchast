import re
from urllib.parse import quote

from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.contrib import admin
from django.http import HttpResponseRedirect
from django.urls import include, path, re_path, reverse
from django.views.generic import RedirectView

# 403: tarjima qilingan, dizayn tizimidagi sahifa (menejer panelida — panel qobig'ida)
handler403 = "apps.core.views.permission_denied"

# docker/caddy/site.caddy dagi /media/* sarlavhasi bilan bir xil
MEDIA_CSP = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox"


def admin_redirect(request, rest):
    """Eski `/admin/<bo'lim>` manzili → `/manager/boshqaruv/<bo'lim>` (til va so'rov parametrlari saqlanadi)."""
    query = request.META.get("QUERY_STRING", "")
    return HttpResponseRedirect(reverse("admin:index") + quote(rest, safe="/~") + (f"?{query}" if query else ""))


urlpatterns = [
    path("", include("apps.pages.seo_urls")),  # sitemap.xml, robots.txt (tilsiz)
    path("", include("apps.mobile.urls")),  # sw.js, favicon.ico, .well-known (tilsiz)
]

urlpatterns += i18n_patterns(
    path("", include("apps.mobile.i18n_urls")),  # manifest, offline sahifa (joriy tilda)
    # Bitta panel: katalog, narx qoidalari va h.k. menejer paneli ichida. Eski /admin/... havolalari ham ishlaydi
    path("manager/boshqaruv/", admin.site.urls),
    path("admin/", RedirectView.as_view(pattern_name="admin:index")),
    path("admin/<path:rest>", admin_redirect),
    path("manager/", include("apps.manager.urls")),
    path("sorov/", include("apps.inquiries.urls")),
    path("buyurtma/", include("apps.orders.urls")),
    path("katalog/", include("apps.catalog.urls")),
    path("tg/", include("apps.telegram_app.urls")),  # Telegram Mini App
    path("", include("apps.customers.urls")),
    path("", include("apps.pages.urls")),
    prefix_default_language=False,
)


def serve_media(request, path, document_root=None):
    """Lokal (DEBUG) rejimda ochiq media: production'dagi Caddy sarlavhalari bilan bir xil himoya —
    yuklangan fayl (masalan, rasm o'rniga HTML/SVG) sayt nomidan skript ishlata olmasin."""
    from django.views.static import serve

    response = serve(request, path, document_root=document_root)
    response["Content-Security-Policy"] = MEDIA_CSP
    response["X-Content-Type-Options"] = "nosniff"
    return response


if settings.DEBUG:
    urlpatterns += [
        re_path(
            r"^%s(?P<path>.*)$" % re.escape(settings.MEDIA_URL.lstrip("/")),
            serve_media,
            kwargs={"document_root": settings.MEDIA_ROOT},
        ),
    ]
