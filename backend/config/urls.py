from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("apps.pages.seo_urls")),  # sitemap.xml, robots.txt (tilsiz)
    path("", include("apps.mobile.urls")),  # sw.js, favicon.ico, .well-known (tilsiz)
]

urlpatterns += i18n_patterns(
    path("", include("apps.mobile.i18n_urls")),  # manifest, offline sahifa (joriy tilda)
    path("manager/", include("apps.manager.urls")),
    path("sorov/", include("apps.inquiries.urls")),
    path("buyurtma/", include("apps.orders.urls")),
    path("katalog/", include("apps.catalog.urls")),
    path("tg/", include("apps.telegram_app.urls")),  # Telegram Mini App
    path("", include("apps.customers.urls")),
    path("", include("apps.pages.urls")),
    prefix_default_language=False,
)

if settings.DEBUG:
    from django.conf.urls.static import static

    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
