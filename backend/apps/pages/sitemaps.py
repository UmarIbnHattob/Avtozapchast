"""sitemap.xml: statik sahifalar, tahrirlanadigan sahifalar va katalogdagi qismlar (4 til, hreflang bilan)."""

from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from apps.catalog.models import Part

from .models import Page


class I18nSitemap(Sitemap):
    i18n = True
    alternates = True
    x_default = True
    protocol = "https"


class StaticViewSitemap(I18nSitemap):
    priority = 0.7
    changefreq = "weekly"

    def items(self):
        return [
            "pages:home",
            "inquiries:create",
            "catalog:list",
            "pages:delivery",
            "pages:payment",
            "pages:returns",
            "pages:contacts",
            "mobile:app",
        ]

    def location(self, item):
        return reverse(item)


class PageSitemap(I18nSitemap):
    priority = 0.3
    changefreq = "monthly"

    def items(self):
        return Page.objects.filter(is_published=True).order_by("slug")

    def lastmod(self, obj):
        return obj.updated_at


class PartSitemap(I18nSitemap):
    priority = 0.5
    changefreq = "weekly"
    limit = 5000

    def items(self):
        return Part.objects.filter(show_in_catalog=True).select_related("brand").order_by("pk")

    def lastmod(self, obj):
        return obj.updated_at


SITEMAPS = {"static": StaticViewSitemap, "pages": PageSitemap, "parts": PartSitemap}
