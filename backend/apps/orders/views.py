"""Mijoz uchun buyurtma sahifalari: holat (maxfiy havola), raqam + telefon orqali topish, qaytarish so'rovi."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache

from apps.customers.security import client_ip, hit, rate_limited
from apps.inquiries.models import Inquiry

from .forms import OrderLookupForm, ReturnRequestForm
from .models import Order, ReturnRequest
from .services import can_request_return, create_return_request, return_deadline_for, return_preview

LOOKUP_RATE_LIMIT = 10
LOOKUP_WINDOW = 60 * 60


def _get_order(token):
    return get_object_or_404(Order.objects.select_related("customer", "region", "inquiry"), token=token)


@never_cache
def public(request, token):
    order = _get_order(token)
    items = list(order.items.all())
    returns = list(ReturnRequest.objects.filter(order_item__order=order).select_related("order_item"))
    cancellation = getattr(order, "cancellation", None) if order.status == Order.Status.CANCELLED else None
    return render(
        request,
        "orders/public.html",
        {
            "order": order,
            "items": items,
            "timeline": order.timeline(),
            "shipments": list(order.shipments.all()),
            "returns": returns,
            "cancellation": cancellation,
            "can_return": can_request_return(order),
            "return_deadline": return_deadline_for(order),
            "is_new": bool(request.GET.get("new")),
            "show_telegram": not order.customer.telegram_id,
            "awaiting_advance": order.status == Order.Status.AWAITING_ADVANCE,
        },
    )


def _lookup_target(number: str, phone: str) -> str | None:
    """Raqam + telefon bo'yicha buyurtma yoki so'rov sahifasi. Prefikssiz raqamda ikkalasi tekshiriladi."""
    candidates = [number] if number[:1] in ("B", "Z") else ["B" + number, "Z" + number]
    for candidate in candidates:
        if candidate.startswith("Z"):
            record = Inquiry.objects.select_related("customer").filter(number=candidate).first()
        else:
            record = Order.objects.select_related("customer").filter(number=candidate).first()
        if record and record.customer.phone == phone:
            return record.get_public_url()
    return None


@never_cache
def lookup(request):
    status = 200
    if request.method == "POST":
        form = OrderLookupForm(request.POST)
        # Faqat muvaffaqiyatsiz qidiruvlar hisoblanadi: o'z buyurtmasini tez-tez tekshiradigan mijoz
        # (yoki bitta mobil NAT ortidagi ko'p mijoz) bloklanib qolmasin
        rate_key = f"lookup:{client_ip(request)}"
        if rate_limited(rate_key, LOOKUP_RATE_LIMIT, LOOKUP_WINDOW, increment=False):
            form.is_valid()
            form.add_error(None, _("Too many attempts. Please try again later."))
            status = 429
        elif form.is_valid():
            target = _lookup_target(form.cleaned_data["number"], form.cleaned_data["phone"])
            if target:
                return redirect(target)
            hit(rate_key, LOOKUP_WINDOW)
            # Umumiy xabar: raqam bormi yoki telefon mos kelmadimi — oshkor qilinmaydi
            form.add_error(None, _("Nothing was found for this number and phone. Check the data and try again."))
            status = 404
        else:
            status = 400
    else:
        form = OrderLookupForm()
    return render(request, "orders/lookup.html", {"form": form}, status=status)


@never_cache
def return_request(request, token):
    order = _get_order(token)
    if not can_request_return(order):
        messages.info(request, _("A return can no longer be requested for this order."))
        return redirect(order.get_public_url())
    items = [item for item in order.items.all() if item.quantity - item.returned_quantity > 0]
    if not items:
        messages.info(request, _("All parts of this order have already been returned."))
        return redirect(order.get_public_url())
    show_accept = False
    if request.method == "POST":
        form = ReturnRequestForm(request.POST, request.FILES, items=items)
        if form.is_valid():
            cd = form.cleaned_data
            try:
                create_return_request(
                    cd["order_item"], cd["quantity"], cd["reason"], description=cd["description"],
                    photo=cd.get("photo"), confirm_zero_refund=cd.get("accept_no_refund", False),
                )
            except ValidationError as exc:
                if any(e.code == "zero_refund" for e in exc.error_list):
                    # Mijoz ogohlantiriladi va tasdiqlash belgisi ko'rsatiladi
                    show_accept = True
                for msg in exc.messages:
                    form.add_error(None, msg)
            else:
                messages.success(
                    request, _("Your return request has been sent. The manager will contact you shortly.")
                )
                return redirect(order.get_public_url())
    else:
        form = ReturnRequestForm(items=items)
    return render(
        request,
        "orders/return.html",
        {
            "order": order,
            "form": form,
            "return_deadline": return_deadline_for(order),
            "preview": return_preview(order),
            "show_accept": show_accept or bool(form.is_bound and form.data.get("accept_no_refund")),
        },
        status=400 if form.is_bound and form.errors else 200,
    )
