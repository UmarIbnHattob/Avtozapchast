"""Yordamchi katalog: ilgari olib kelingan qismlar, garaj bo'yicha filtr, qism sahifasi, raqam bo'yicha qidiruv."""

from urllib.parse import urlencode

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Case, IntegerField, Value, When
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _

from apps.core.utils import clean_part_number
from apps.vehicles.models import Make, VehicleModel, VehicleType

from .models import Category, Part
from .services import filter_for_vehicle, find_by_number, match_categories, search_parts

PAGE_SIZE = 24


def _int_or_none(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def catalog_queryset():
    return Part.objects.filter(show_in_catalog=True).select_related("brand", "category__parent__parent").prefetch_related("images")


def _vehicle_filter(request):
    """Qaysi avtomobil bo'yicha filtrlash: ?all=1 — filtr yo'q; GET dagi marka; kirgan mijozning tanlangan
    avtomobili. Ro'yxatdan o'tmagan mijozda brauzer (JS) garajdagi avtomobilni GET parametrlariga qo'shadi."""
    if request.GET.get("all"):
        return None
    if "make" in request.GET and not request.GET.get("make"):
        # Filtr shaklida "Barcha markalar" tanlangan — avtomobil bo'yicha filtr yo'q
        return None
    make_id = _int_or_none(request.GET.get("make"))
    if make_id:
        make = Make.objects.filter(pk=make_id).first()
        if not make:
            return None
        model = None
        model_id = _int_or_none(request.GET.get("model"))
        if model_id:
            model = VehicleModel.objects.filter(pk=model_id, make=make).first()
        year = _int_or_none(request.GET.get("year"))
        return {"make": make, "model": model, "year": year, "source": "garage" if request.GET.get("garage") else "query"}
    customer = getattr(request, "customer", None)
    if customer:
        vehicle = customer.garage.select_related("make", "model").filter(is_primary=True, make__isnull=False).first()
        if vehicle:
            return {"make": vehicle.make, "model": vehicle.model, "year": vehicle.year, "source": "garage"}
    return None


def vehicle_label(vehicle) -> str:
    parts = [vehicle["make"].name]
    if vehicle["model"]:
        parts.append(vehicle["model"].name)
    if vehicle["year"]:
        parts.append(str(vehicle["year"]))
    return " ".join(parts)


def part_list(request):
    qs = catalog_queryset()
    categories = Category.objects.active().roots().prefetch_related("children")
    vehicle_types = VehicleType.objects.all()

    category = None
    category_slug = request.GET.get("category", "").strip()
    if category_slug:
        category = Category.objects.select_related("parent__parent").filter(slug=category_slug).first()
        if category:
            # Kategoriya va uning barcha ichki kategoriyalari (3 darajagacha)
            qs = qs.filter(category_id__in=category.descendant_ids())
    vtype = None
    type_code = request.GET.get("type", "").strip()
    if type_code:
        vtype = VehicleType.objects.filter(code=type_code).first()
        if vtype:
            qs = qs.filter(vehicle_type=vtype)
    q = request.GET.get("q", "").strip()[:100]
    if q:
        qs = search_parts(q, qs)

    vehicle = _vehicle_filter(request)
    if vehicle:
        qs = filter_for_vehicle(qs, vehicle["make"].pk, vehicle["model"].pk if vehicle["model"] else None, vehicle["year"])

    # "Omborda bor" chipi faqat shu ro'yxatda ombordagi qism bo'lsa (yoki filtr yoqilgan bo'lsa) chiqadi
    only_stock = request.GET.get("stock") == "1"
    has_stock = only_stock or qs.filter(in_stock=True).exists()
    if only_stock:
        qs = qs.filter(in_stock=True)

    qs = qs.order_by("-created_at", "pk")
    page = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page"))

    all_url = _vehicle_all_url(request, "catalog:list")
    return render(
        request,
        "catalog/list.html",
        {
            "page_obj": page,
            "parts": page.object_list,
            "categories": categories,
            "vehicle_types": vehicle_types,
            "category": category,
            "vtype": vtype,
            "q": q,
            "suggested_categories": match_categories(q) if q and not category else [],
            "vehicle": vehicle,
            "vehicle_label": vehicle_label(vehicle) if vehicle else "",
            "all_url": all_url,
            "only_stock": only_stock,
            "has_stock": has_stock,
            "stock_url": _stock_url(request, not only_stock),
            "show_all": bool(request.GET.get("all")),
            "makes": Make.objects.filter(is_active=True),
        },
    )


def part_detail(request, pk, slug):
    part = get_object_or_404(catalog_queryset(), pk=pk)
    if slug != part.slug:
        return redirect(part.get_absolute_url(), permanent=True)
    fitments = part.fitments.select_related("make", "model", "modification").all()
    analogs = [a for a in part.analogs() if a.show_in_catalog]
    return render(
        request,
        "catalog/part.html",
        {"part": part, "images": part.gallery(), "fitments": fitments, "analogs": analogs},
    )


def looks_like_number(query: str) -> bool:
    """So'rov qism raqamiga o'xshaydimi: bitta so'z (bo'shliqsiz), tozalangandan keyin kamida 5 belgi va
    raqam bor. "amortizator 2015", "W211", "2015" kabi matnlar raqam hisoblanmaydi."""
    query = (query or "").strip()
    if not query or any(ch.isspace() for ch in query):
        return False
    clean = clean_part_number(query)
    return len(clean) >= 5 and any(ch.isdigit() for ch in clean)


def _vehicle_all_url(request, url_name: str) -> str:
    """"Barcha qismlar" havolasi: joriy filtrlar saqlanadi, avtomobil filtri olib tashlanadi."""
    params = {k: v for k, v in request.GET.items() if k not in ("make", "model", "year", "garage", "page", "all")}
    params["all"] = "1"
    return reverse(url_name) + "?" + urlencode(params)


def _stock_url(request, enable: bool) -> str:
    """"Omborda bor" chipi: qolgan filtrlar saqlanadi, sahifa raqami tashlanadi."""
    params = {k: v for k, v in request.GET.items() if k not in ("stock", "page")}
    if enable:
        params["stock"] = "1"
    return reverse("catalog:list") + ("?" + urlencode(params) if params else "")


def search(request):
    q = request.GET.get("q", "").strip()[:100]
    vehicle = _vehicle_filter(request)
    by_number = False
    page = None
    has_unfiltered = False
    if q:
        # 1) Katalogdagi aniq raqam (bo'shliq bilan yozilgan bo'lsa ham) va uning analoglari
        exact = []
        if any(ch.isdigit() for ch in q):
            exact = [p.pk for p in find_by_number(q)]
        qs = catalog_queryset()
        if exact:
            qs = qs.filter(pk__in=exact)
            by_number = qs.exists()
        if not by_number:
            qs = search_parts(q, catalog_queryset())
        has_unfiltered = qs.exists()
        if not has_unfiltered and looks_like_number(q):
            messages.info(
                request,
                _("Part number %(number)s is not in our catalogue yet. Send a request — the manager will find it for you.")
                % {"number": q},
            )
            return redirect(reverse("inquiries:create") + "?" + urlencode({"number": q}))
        if vehicle:
            qs = filter_for_vehicle(
                qs, vehicle["make"].pk, vehicle["model"].pk if vehicle["model"] else None, vehicle["year"]
            )
        if by_number:
            # Aniq raqam birinchi, keyin analoglar
            clean = clean_part_number(q)
            qs = qs.annotate(
                exact_first=Case(When(number_clean=clean, then=Value(0)), default=Value(1), output_field=IntegerField())
            ).order_by("exact_first", "-created_at", "pk")
        else:
            qs = qs.order_by("-created_at", "pk")
        page = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page"))
    return render(
        request,
        "catalog/search.html",
        {
            "q": q,
            "page_obj": page,
            "results": list(page.object_list) if page else [],
            "suggested_categories": match_categories(q) if q and not by_number else [],
            "by_number": by_number,
            "vehicle": vehicle,
            "vehicle_label": vehicle_label(vehicle) if vehicle else "",
            "all_url": _vehicle_all_url(request, "catalog:search"),
            "has_unfiltered": has_unfiltered,
            "wizard_query": _wizard_query(q, vehicle),
        },
    )


def _wizard_query(q: str, vehicle) -> str:
    """Qidiruvdan so'rov ustasiga: matn qism NOMI sifatida, tanlangan avtomobil bilan."""
    params = {}
    if q:
        params["name"] = q
    if vehicle:
        params["make"] = vehicle["make"].pk
        if vehicle["model"]:
            params["model"] = vehicle["model"].pk
        if vehicle["year"]:
            params["year"] = vehicle["year"]
    return urlencode(params)
