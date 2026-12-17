"""Til prefiksli manzillar (/ru/manifest.webmanifest, /ru/offline/, /ru/ilova/ ...)."""

from django.urls import path

from . import views

app_name = "mobile"
urlpatterns = [
    path("manifest.webmanifest", views.manifest, name="manifest"),
    path("manager/manifest.webmanifest", views.manager_manifest, name="manager_manifest"),
    path("offline/", views.offline, name="offline"),
    # Android ilova (APK) — do'konlarsiz, saytdan yuklab olinadi
    path("ilova/", views.app_page, name="app"),
    path("ilova/yuklab-olish/", views.app_download, name="app_download"),
]
