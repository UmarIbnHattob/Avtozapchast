"""Saytdagi so'rov ustasi (4 qadam) va so'rovning maxfiy havoladagi sahifasi."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache

from apps.catalog.models import Part
from apps.core.utils import normalize_vin
from apps.customers.models import Customer, GarageVehicle
from apps.customers.security import client_ip, current_customer, hit, rate_limited
from apps.orders.services import create_order_from_quotes, selection_totals
from apps.vehicles.models import Make, VehicleModel

from .forms import ChooseDeliveryForm, InquiryForm, InquiryItemFormSet
from .models import Inquiry, Quote
from .services import create_inquiry, get_or_create_customer

# Bitta IP manzildan soatiga ko'pi bilan shuncha so'rov (spamdan himoya)
INQUIRY_RATE_LIMIT = 10
RATE_WINDOW = 60 * 60


def _int_or_none(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _prefill(request, customer):
    """GET parametrlari (bosh sahifa, katalog, qidiruv) va kirgan mijoz ma'lumotidan boshlang'ich qiymatlar."""
    initial = {}
    item = {"quantity": 1}
    vin = normalize_vin(request.GET.get("vin", ""))[:20]
    if vin:
        initial["vin"] = vin
    if request.GET.get("name"):
        item["name"] = request.GET["name"].strip()[:255]
    if request.GET.get("number"):
        item["part_number"] = request.GET["number"].strip()[:64]
    part_id = _int_or_none(request.GET.get("part"))
    if part_id:
        part = Part.objects.select_related("brand").filter(pk=part_id).first()
        if part:
            item["name"] = part.name
            item["part_number"] = part.number
            item["note"] = _("From the catalogue: %(brand)s %(number)s") % {
                "brand": part.brand.name,
                "number": part.number,
            }
    make_id = _int_or_none(request.GET.get("make"))
    if make_id and Make.objects.filter(pk=make_id, is_active=True).exists():
        initial["make"] = make_id
        model_id = _int_or_none(request.GET.get("model"))
        if model_id and VehicleModel.objects.filter(pk=model_id, make_id=make_id).exists():
            initial["model"] = model_id
    year = _int_or_none(request.GET.get("year"))
    if year and 1950 <= year <= 2100:
        initial["year"] = year
    if customer:
        initial.update(
            {
                "customer_name": customer.name,
                "phone": customer.phone or "",
                "region": customer.region_id,
                "customer_type": customer.customer_type,
                "workshop_name": customer.workshop_name,
            }
        )
    return initial, item


def _update_logged_in_customer(customer: Customer, data: dict) -> list[str]:
    """Kirgan mijozning bo'sh maydonlarini to'ldiradi. Qo'shimcha izoh qatorlarini qaytaradi."""
    notes = []
    changed = []
    for field, value in (
        ("name", data.get("customer_name")),
        ("region", data.get("region")),
        ("workshop_name", data.get("workshop_name")),
    ):
        if value and not getattr(customer, field):
            setattr(customer, field, value)
            changed.append(field)
    if data.get("customer_type") == Customer.Type.WORKSHOP and customer.customer_type != Customer.Type.WORKSHOP:
        customer.customer_type = Customer.Type.WORKSHOP
        changed.append("customer_type")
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


def _save_to_garage(customer: Customer, data: dict):
    make, model, vin, year = data.get("make"), data.get("model"), data.get("vin") or "", data.get("year")
    if not (make or vin):
        return
    exists = customer.garage.filter(make=make, model=model, year=year, vin=vin).exists()
    if exists:
        return
    GarageVehicle.objects.create(
        customer=customer,
        vehicle_type=data.get("vehicle_type") or (model.vehicle_type if model else None),
        make=make,
        model=model,
        year=year,
        vin=vin,
        is_primary=not customer.garage.filter(is_primary=True).exists(),
    )


def create(request):
    customer = current_customer(request)
    rate_key = f"inquiry:{client_ip(request)}"
    status = 200
    if request.method == "POST":
        form = InquiryForm(request.POST, request.FILES)
        formset = InquiryItemFormSet(request.POST, request.FILES, prefix="items")
        if rate_limited(rate_key, INQUIRY_RATE_LIMIT, RATE_WINDOW, increment=False):
            form.is_valid()
            form.add_error(None, _("Too many requests from your network. Please try again in an hour or write to us in Telegram."))
            status = 429
        else:
            form_ok = form.is_valid()
            formset_ok = formset.is_valid()
            if request.POST.get("website"):
                # Honeypot to'ldirilgan — bot. Hisoblagich oshiriladi.
                hit(rate_key, RATE_WINDOW)
            if form_ok and formset_ok:
                inquiry = _create_from_forms(request, customer, form.cleaned_data, formset)
                hit(rate_key, RATE_WINDOW)
                return redirect(inquiry.get_public_url() + "?new=1")
            status = 400
        # Xatoli shaklda brauzer fayllarni qayta yubormaydi — mijozga rasmlarni qayta biriktirishni aytamiz
        photos_dropped = any(f for f in request.FILES.values())
    else:
        initial, item_initial = _prefill(request, customer)
        form = InquiryForm(initial=initial)
        formset = InquiryItemFormSet(prefix="items", initial=[item_initial])
        photos_dropped = False
    return render(
        request,
        "inquiries/create.html",
        {"form": form, "formset": formset, "photos_dropped": photos_dropped},
        status=status,
    )


def _create_from_forms(request, customer, data, formset) -> Inquiry:
    language = get_language() or "uz"
    comment = (data.get("comment") or "").strip()
    if customer:
        notes = _update_logged_in_customer(customer, data)
        if notes:
            comment = "\n".join([comment, *notes]).strip()
        if data.get("save_to_garage"):
            _save_to_garage(customer, data)
    else:
        customer = get_or_create_customer(
            phone=data["phone"],
            name=data.get("customer_name", ""),
            region=data.get("region"),
            customer_type=data.get("customer_type", ""),
            workshop_name=data.get("workshop_name", ""),
            language=language,
            consent=True,
        )
    items = []
    for item_form in formset.forms:
        cd = getattr(item_form, "cleaned_data", None) or {}
        if not cd.get("name"):
            continue
        items.append(
            {
                "name": cd["name"],
                "part_number": cd.get("part_number", ""),
                "quantity": cd.get("quantity") or 1,
                "note": cd.get("note", ""),
                "photo": cd.get("photo"),
            }
        )
    model = data.get("model")
    return create_inquiry(
        customer,
        items,
        channel="site",
        language=language,
        vin=data.get("vin", ""),
        vehicle_type=data.get("vehicle_type") or (model.vehicle_type if model else None),
        make=data.get("make"),
        model=model,
        vehicle_text=(data.get("vehicle_text") or "").strip(),
        year=data.get("year"),
        engine=(data.get("engine") or "").strip(),
        registration_photo=data.get("registration_photo") or "",
        region=data.get("region"),
        contact_method=data.get("contact_method") or Inquiry.ContactMethod.CALL,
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
            "errors": errors,
            "delivery_form": delivery_form,
            "is_new": bool(request.GET.get("new")),
            "show_telegram": show_telegram,
            "orders": list(inquiry.orders.all()) if inquiry.status == Inquiry.Status.ACCEPTED else [],
        },
        status=400 if errors or (delivery_form.is_bound and delivery_form.errors) else 200,
    )
