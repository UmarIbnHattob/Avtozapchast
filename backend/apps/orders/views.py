"""Mijoz uchun buyurtma sahifalari: holat (maxfiy havola), raqam + telefon orqali topish, qaytarish so'rovi."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache

from apps.customers.security import client_ip, rate_limited
from apps.inquiries.models import Inquiry

from .forms import OrderLookupForm, ReturnRequestForm
from .models import Order, ReturnRequest
from .services import can_request_return, create_return_request, return_deadline_for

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


@never_cache
def lookup(request):
    status = 200
    if request.method == "POST":
        form = OrderLookupForm(request.POST)
        rate_key = f"lookup:{client_ip(request)}"
        if rate_limited(rate_key, LOOKUP_RATE_LIMIT, LOOKUP_WINDOW):
            form.is_valid()
            form.add_error(None, _("Too many attempts. Please try again later."))
            status = 429
        elif form.is_valid():
            number = form.cleaned_data["number"]
            phone = form.cleaned_data["phone"]
            target = None
            if number.startswith("Z"):
                inquiry = Inquiry.objects.select_related("customer").filter(number=number).first()
                if inquiry and inquiry.customer.phone == phone:
                    target = inquiry.get_public_url()
            else:
                order = Order.objects.select_related("customer").filter(number=number).first()
                if order and order.customer.phone == phone:
                    target = order.get_public_url()
            if target:
                return redirect(target)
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
    if request.method == "POST":
        form = ReturnRequestForm(request.POST, request.FILES, items=items)
        if form.is_valid():
            cd = form.cleaned_data
            try:
                create_return_request(
                    cd["order_item"], cd["quantity"], cd["reason"], description=cd["description"], photo=cd.get("photo")
                )
            except ValidationError as exc:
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
        {"order": order, "form": form, "return_deadline": return_deadline_for(order)},
        status=400 if form.is_bound and form.errors else 200,
    )
