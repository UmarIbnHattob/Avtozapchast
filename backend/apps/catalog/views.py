"""Yordamchi katalog: ilgari olib kelingan qismlar, garaj bo'yicha filtr, qism sahifasi, raqam bo'yicha qidiruv."""

from urllib.parse import urlencode

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _

from apps.core.utils import clean_part_number
from apps.vehicles.models import Make, VehicleModel, VehicleType

from .models import Category, Part
from .services import filter_for_vehicle, find_by_number, search_parts

PAGE_SIZE = 24


def _int_or_none(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def catalog_queryset():
    return Part.objects.filter(show_in_catalog=True).select_related("brand", "category").prefetch_related("images")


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
    categories = Category.objects.filter(parent__isnull=True).prefetch_related("children")
    vehicle_types = VehicleType.objects.all()

    category = None
    category_slug = request.GET.get("category", "").strip()
    if category_slug:
        category = Category.objects.filter(slug=category_slug).first()
        if category:
            qs = qs.filter(Q(category=category) | Q(category__parent=category))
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

    qs = qs.order_by("-created_at", "pk")
    page = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page"))

    # "Barcha qismlar" havolasi: joriy filtrlar saqlanadi, avtomobil filtri olib tashlanadi
    params = {k: v for k, v in request.GET.items() if k not in ("make", "model", "year", "garage", "page", "all")}
    params["all"] = "1"
    all_url = reverse("catalog:list") + "?" + urlencode(params)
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
            "vehicle": vehicle,
            "vehicle_label": vehicle_label(vehicle) if vehicle else "",
            "all_url": all_url,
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
        {"part": part, "images": list(part.images.all()), "fitments": fitments, "analogs": analogs},
    )


def looks_like_number(query: str) -> bool:
    clean = clean_part_number(query)
    return len(clean) >= 4 and any(ch.isdigit() for ch in clean)


def search(request):
    q = request.GET.get("q", "").strip()[:100]
    results = []
    by_number = False
    if q:
        if looks_like_number(q):
            # Avval aniq raqam (va analoglari), keyin qisman moslik va nom bo'yicha
            results = [p for p in find_by_number(q) if p.show_in_catalog]
            by_number = bool(results)
            if not results:
                results = list(search_parts(q, catalog_queryset()).order_by("-created_at")[: PAGE_SIZE * 2])
            if not results:
                messages.info(
                    request,
                    _("Part number %(number)s is not in our catalogue yet. Send a request — the manager will find it for you.")
                    % {"number": q},
                )
                return redirect(reverse("inquiries:create") + "?" + urlencode({"number": q}))
        else:
            results = list(search_parts(q, catalog_queryset()).order_by("-created_at")[: PAGE_SIZE * 2])
    return render(request, "catalog/search.html", {"q": q, "results": results, "by_number": by_number})
