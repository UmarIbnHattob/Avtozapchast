"""Tilsiz manzillar: service worker, favicon.ico, .well-known fayllari."""

from django.urls import path

from . import views

urlpatterns = [
    path("sw.js", views.service_worker, name="service_worker"),
    path("favicon.ico", views.favicon, name="favicon"),
    path(".well-known/assetlinks.json", views.assetlinks, name="assetlinks"),
    path(".well-known/apple-app-site-association", views.apple_app_site_association, name="apple_app_site_association"),
]
