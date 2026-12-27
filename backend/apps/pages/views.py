"""Ma'lumot sahifalari: bosh sahifa, yetkazish, to'lov, qaytarish, aloqa, tahrirlanadigan sahifalar."""

from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET

from apps.catalog.models import Part
from apps.core.models import BusinessSettings, Region
from apps.core.services import lead_time_range
from apps.core.utils import percent_of
from apps.orders.services import advance_terms, return_commission_split

from .models import Page


def home(request):
    parts = (
        Part.objects.filter(show_in_catalog=True)
        .select_related("brand", "category__parent__parent")
        .prefetch_related("images")
        .order_by("-created_at")[:4]
    )
    return render(request, "pages/home.html", {"latest_parts": parts, "regions_count": Region.objects.filter(is_active=True).count()})


def delivery(request):
    earliest, latest = lead_time_range()
    return render(
        request,
        "pages/delivery.html",
        {"regions": Region.objects.filter(is_active=True), "example_from": earliest, "example_to": latest},
    )


def cancellation_example(biz: BusinessSettings) -> dict:
    """Bekor qilish hisob-kitobi namunasi (docs/03: tovar 10 000 000, yo'lkira 500 000) — foizlar sozlamadan."""
    goods = 10_000_000
    travel = 500_000
    percent, advance = advance_terms(goods, settings=biz)
    commission = percent_of(goods, biz.cancellation_commission_percent)
    refund = max(0, advance - travel - commission)
    return {
        "goods": goods,
        "advance_percent": percent,
        "advance": advance,
        "travel": travel,
        "commission_percent": biz.cancellation_commission_percent,
        "commission": commission,
        "refund": refund,
        "negative": advance - travel - commission < 0,
    }


def return_example(biz: BusinessSettings) -> dict:
    """Mijoz xatosida qaytarish namunasi — foiz va hisoblash asosi sozlamadan (orders.services bilan bir xil formula)."""
    goods = 10_000_000
    percent = biz.return_commission_percent
    by_goods_total = biz.return_commission_base == BusinessSettings.ReturnCommissionBase.GOODS_TOTAL
    rows = []
    for part in (2_000_000, 5_000_000):
        nominal, commission, refund = return_commission_split(part, goods if by_goods_total else part, percent)
        rows.append({"part": part, "nominal": nominal, "commission": commission, "refund": refund})
    return {
        "goods": goods,
        "percent": percent,
        "by_goods_total": by_goods_total,
        "nominal": percent_of(goods, percent),
        "rows": rows,
    }


def payment(request):
    biz = BusinessSettings.get()
    return render(request, "pages/payment.html", {"example": cancellation_example(biz)})


def returns(request):
    return render(request, "pages/returns.html", {"example": return_example(BusinessSettings.get())})


def contacts(request):
    return render(request, "pages/contacts.html")


def page(request, slug):
    obj = get_object_or_404(Page, slug=slug, is_published=True)
    return render(request, "pages/page.html", {"page": obj, "blocks": obj.blocks()})


@require_GET
@cache_control(max_age=3600, public=True)
def robots_txt(request):
    from django.conf import settings

    lines = [
        "User-agent: *",
        "Disallow: /admin/",
        "Disallow: /manager/",
        "Disallow: /sorov/",
        "Allow: /sorov/$",
        "Disallow: /buyurtma/",
        "Disallow: /kabinet/",
        "Disallow: /garaj/",
        "Disallow: /kirish/",
        "Disallow: /ilova/yuklab-olish/",  # APK fayli: botlar yuklab olishlar sonini oshirmasin
    ]
    # Til prefiksli manzillar ham (masalan, /ru/sorov/<token>/)
    for code, _name in settings.LANGUAGES:
        if code == settings.LANGUAGE_CODE:
            continue
        lines += [
            f"Disallow: /{code}/admin/",
            f"Disallow: /{code}/manager/",
            f"Disallow: /{code}/sorov/",
            f"Allow: /{code}/sorov/$",
            f"Disallow: /{code}/buyurtma/",
            f"Disallow: /{code}/kabinet/",
            f"Disallow: /{code}/garaj/",
            f"Disallow: /{code}/kirish/",
            f"Disallow: /{code}/ilova/yuklab-olish/",
        ]
    lines += ["", f"Sitemap: {settings.SITE_URL}/sitemap.xml", ""]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")
