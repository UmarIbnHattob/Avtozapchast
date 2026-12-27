"""Saytdagi so'rov shakli (bitta sahifa) va so'rovning maxfiy havoladagi sahifasi."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache

from apps.catalog.models import Part
from apps.core.utils import normalize_vin
from apps.customers.models import Customer
from apps.customers.security import client_ip, current_customer, hit, rate_limited
from apps.orders.forms import parse_amount
from apps.orders.services import create_order_from_quotes, selection_totals
from apps.vehicles.models import Make, VehicleModel

from .forms import ChooseDeliveryForm, InquiryForm
from .models import Inquiry, Quote
from .parsing import parse_vehicle
from .services import create_inquiry, get_or_create_customer

# Bitta IP manzildan soatiga ko'pi bilan shuncha so'rov (spamdan himoya)
INQUIRY_RATE_LIMIT = 10
RATE_WINDOW = 60 * 60


def _int_or_none(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _line(value, limit=255) -> str:
    return " ".join((value or "").split())[:limit]


def _prefill(request, customer):
    """GET parametrlari (bosh sahifa, garaj, katalog, qidiruv) va kirgan mijoz ma'lumotidan boshlang'ich qiymatlar."""
    params = request.GET
    vehicle = _line(params.get("vehicle"), 200)
    if not vehicle:
        words = []
        make = Make.objects.filter(pk=_int_or_none(params.get("make")), is_active=True).first()
        if make:
            words.append(make.name)
            model = VehicleModel.objects.filter(pk=_int_or_none(params.get("model")), make=make).first()
            if model:
                words.append(model.name)
        year = _int_or_none(params.get("year"))
        if year and 1950 <= year <= 2100:
            words.append(str(year))
        words.append(normalize_vin(params.get("vin", ""))[:20])
        vehicle = " ".join(w for w in words if w)

    name, number = _line(params.get("name")), _line(params.get("number"), 64)
    part = Part.objects.select_related("brand").filter(pk=_int_or_none(params.get("part"))).first()
    if part:
        name, number = f"{part.name} {part.brand.name}", part.number
    # Raqam qavsda ko'rsatiladi — parse_parts uni qaytadan ajratib oladi
    initial = {"vehicle": vehicle, "parts": f"{name} ({number})" if name and number else name or number}
    if customer:
        initial.update({"customer_name": customer.name, "phone": customer.phone or ""})
    return initial


def _update_logged_in_customer(customer: Customer, data: dict) -> list[str]:
    """Kirgan mijozning bo'sh maydonlarini to'ldiradi. Qo'shimcha izoh qatorlarini qaytaradi."""
    notes = []
    changed = []
    if data.get("customer_name") and not customer.name:
        customer.name = data["customer_name"]
        changed.append("name")
    phone = data["phone"]
    if not customer.phone:
        if not Customer.objects.filter(phone=phone).exclude(pk=customer.pk).exists():
            customer.phone = phone
            changed.append("phone")
        else:
            notes.append(_("Contact phone: %(phone)s") % {"phone": phone})
    elif customer.phone != phone:
        notes.append(_("Contact phone: %(phone)s") % {"phone": phone})
    if not customer.consent_at:
        customer.consent_at = timezone.now()
        changed.append("consent_at")
    if changed:
        customer.save()
    return notes


def create(request):
    customer = current_customer(request)
    rate_key = f"inquiry:{client_ip(request)}"
    status = 200
    if request.method == "POST":
        form = InquiryForm(request.POST, request.FILES, customer=customer)
        if rate_limited(rate_key, INQUIRY_RATE_LIMIT, RATE_WINDOW, increment=False):
            form.is_valid()
            form.add_error(None, _("Too many requests from your network. Please try again in an hour or write to us in Telegram."))
            status = 429
        else:
            form_ok = form.is_valid()
            if request.POST.get("website"):
                # Honeypot to'ldirilgan — bot. Hisoblagich oshiriladi.
                hit(rate_key, RATE_WINDOW)
            if form_ok:
                inquiry = _create_from_form(customer, form.cleaned_data)
                hit(rate_key, RATE_WINDOW)
                return redirect(inquiry.get_public_url() + "?new=1")
            status = 400
        # Xatoli shaklda brauzer fayllarni qayta yubormaydi — mijozga rasmlarni qayta biriktirishni aytamiz
        photos_dropped = any(f for f in request.FILES.values())
    else:
        form = InquiryForm(initial=_prefill(request, customer), customer=customer)
        photos_dropped = False
    return render(
        request,
        "inquiries/create.html",
        {"form": form, "photos_dropped": photos_dropped},
        status=status,
    )


def _create_from_form(customer, data) -> Inquiry:
    language = get_language() or "uz"
    comment = (data.get("comment") or "").strip()
    if customer:
        notes = _update_logged_in_customer(customer, data)
        if notes:
            comment = "\n".join([comment, *notes]).strip()
    else:
        customer = get_or_create_customer(
            phone=data["phone"], name=data.get("customer_name", ""), language=language, consent=True
        )
    items = data["parts"]
    if data.get("part_photo"):
        items[0]["photo"] = data["part_photo"]
    vehicle = parse_vehicle(data["vehicle"])
    model = VehicleModel.objects.filter(pk=vehicle["model_id"]).select_related("vehicle_type").first()
    return create_inquiry(
        customer,
        items,
        channel="site",
        language=language,
        vin=vehicle["vin"],
        vehicle_type=model.vehicle_type if model else None,
        make_id=vehicle["make_id"],
        model=model,
        vehicle_text=vehicle["vehicle_text"],
        year=vehicle["year"],
        registration_photo=data.get("registration_photo") or "",
        customer_comment=comment,
    )


@never_cache
def public(request, token):
    inquiry = get_object_or_404(
        Inquiry.objects.select_related("customer", "make", "model", "region", "vehicle_type"), token=token
    )
    items = list(inquiry.items.prefetch_related("quotes"))
    selected = {}
    errors = []
    customer = inquiry.customer
    # Profildagi shahar/manzil faqat so'rov egasi o'zi kirgan bo'lsa oldindan to'ldiriladi:
    # maxfiy havola yoki begona telefon bilan yuborilgan so'rov orqali manzil oshkor bo'lmasin
    viewer = current_customer(request)
    owner_logged_in = viewer is not None and viewer.pk == customer.pk
    delivery_initial = {"region": inquiry.region_id}
    if owner_logged_in:
        delivery_initial.update(
            {"region": inquiry.region_id or customer.region_id, "city": customer.city, "address": customer.address}
        )
    if request.method == "POST":
        if not inquiry.can_customer_choose:
            messages.info(request, _("This request can no longer be changed."))
            return redirect(inquiry.get_public_url())
        delivery_form = ChooseDeliveryForm(request.POST)
        chosen: list[Quote] = []
        for item in items:
            value = request.POST.get(f"item_{item.pk}", "")
            selected[item.pk] = value
            if not value or value == "none":
                continue
            quote = next((q for q in item.quotes.all() if str(q.pk) == value), None)
            if quote is None:
                errors.append(_("Invalid option."))
                continue
            if quote.is_expired:
                errors.append(
                    _("The price for “%(name)s” has expired. Please contact the manager.") % {"name": item.name}
                )
                continue
            chosen.append(quote)
        if not chosen and not errors:
            errors.append(_("Choose at least one option."))
        # "Boshqa summa": bo'sh bo'lsa — eng kam oldindan to'lov; chegaralarni servis tekshiradi
        advance = None
        advance_raw = request.POST.get("advance_amount", "").strip()
        if advance_raw:
            try:
                advance = parse_amount(advance_raw)
            except ValidationError as exc:
                errors.extend(exc.messages)
        if delivery_form.is_valid() and not errors:
            cd = delivery_form.cleaned_data
            if not customer.consent_at:
                customer.consent_at = timezone.now()
                customer.save(update_fields=["consent_at"])
            try:
                order = create_order_from_quotes(
                    inquiry,
                    chosen,
                    delivery_method=cd["delivery_method"],
                    region=cd.get("region"),
                    city=cd.get("city", ""),
                    address=cd.get("address", ""),
                    comment=cd.get("comment", ""),
                    advance=advance,
                )
            except ValidationError as exc:
                errors.extend(exc.messages)
            else:
                return redirect(order.get_public_url() + "?new=1")
    else:
        delivery_form = ChooseDeliveryForm(initial=delivery_initial)
        # Birinchi amal qiladigan variant oldindan tanlanmaydi — mijoz o'zi tanlaydi
    show_telegram = bool(request.GET.get("new")) and not customer.telegram_id
    # Jami summalar serverda ham hisoblanadi (JS o'chiq bo'lsa yoki xato bilan qaytganda tanlov saqlanadi);
    # sahifadagi JS shu qoidalar bilan jonli yangilaydi
    chosen_now = [
        quote for item in items for quote in item.quotes.all()
        if selected.get(item.pk) == str(quote.pk) and not quote.is_expired
    ]
    return render(
        request,
        "inquiries/public.html",
        {
            "inquiry": inquiry,
            "items": items,
            "selected": selected,
            "totals": selection_totals(chosen_now),
            "advance_raw": request.POST.get("advance_amount", "").strip()[:20],
            "errors": errors,
            "delivery_form": delivery_form,
            "is_new": bool(request.GET.get("new")),
            "show_telegram": show_telegram,
            "orders": list(inquiry.orders.all()) if inquiry.status == Inquiry.Status.ACCEPTED else [],
        },
        status=400 if errors or (delivery_form.is_bound and delivery_form.errors) else 200,
    )
