"""Til prefiksli manzillar (/ru/manifest.webmanifest, /ru/offline/ ...)."""

from django.urls import path

from . import views

app_name = "mobile"
urlpatterns = [
    path("manifest.webmanifest", views.manifest, name="manifest"),
    path("manager/manifest.webmanifest", views.manager_manifest, name="manager_manifest"),
    path("offline/", views.offline, name="offline"),
]
