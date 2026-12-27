"""Mijoz uchun buyurtma sahifalari: holat (maxfiy havola), raqam + telefon orqali topish, qaytarish so'rovi,
statik QR orqali to'lov haqida xabar ("To'ladim" + chek)."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from apps.core.models import BusinessSettings
from apps.core.utils import format_amount
from apps.customers.security import client_ip, hit, rate_limited
from apps.inquiries.models import Inquiry

from .forms import OrderLookupForm, PaymentClaimForm, ReturnRequestForm, parse_amount
from .models import Order, PaymentClaim, ReturnRequest
from .payments import active_qrs, create_payment_claim, payment_due
from .services import (
    advance_is_open, can_request_return, create_return_request, return_deadline_for, return_preview,
    set_requested_advance,
)

LOOKUP_RATE_LIMIT = 10
LOOKUP_WINDOW = 60 * 60
# "To'ladim" xabarlari: bitta buyurtma + IP bo'yicha va faqat IP bo'yicha (soatiga)
CLAIM_RATE_LIMIT = 6
CLAIM_IP_RATE_LIMIT = 20
CLAIM_WINDOW = 60 * 60
# Mijoz sahifasida ko'rsatiladigan oxirgi to'lov xabarlari
CLAIMS_SHOWN = 5


def _get_order(token):
    return get_object_or_404(Order.objects.select_related("customer", "region", "inquiry"), token=token)


def _claim_form(order, data=None, files=None, qrs=None):
    return PaymentClaimForm(
        data, files, qrs=active_qrs() if qrs is None else qrs,
        receipt_required=BusinessSettings.get().payment_receipt_required,
    )


def _timeline(order):
    """Mijoz sahifasidagi vaqt chizig'i (faqat ko'rinish uchun): Order.timeline() + har bosqich sanasi holat jurnalidan.
    Bekor qilingan / qaytarilgan buyurtmada jurnalda bor bosqichlar "o'tgan" deb ko'rsatiladi va oxiriga yakuniy
    holat qo'shiladi (dizayn §3.5)."""
    dates = {}
    for log in order.status_logs.order_by("created_at", "pk"):
        dates.setdefault(log.status, log.created_at)
    steps = order.timeline()
    for step in steps:
        step["date"] = dates.get(step["status"])
    terminal = None
    if order.status in (Order.Status.CANCELLED, Order.Status.RETURNED):
        for step in steps:
            step["done"] = step["date"] is not None
        terminal = {"status": order.status, "label": order.get_status_display(), "date": dates.get(order.status)}
    return steps, terminal


def _render_public(request, order, claim_form=None, status=200):
    items = list(order.items.all())
    returns = list(ReturnRequest.objects.filter(order_item__order=order).select_related("order_item"))
    cancellation = getattr(order, "cancellation", None) if order.status == Order.Status.CANCELLED else None
    due = payment_due(order)
    qrs = active_qrs() if due else []
    if due and claim_form is None:
        claim_form = _claim_form(order, qrs=qrs)
        claim_form.fields["amount"].initial = due.to_pay or None
    claims = list(order.payment_claims.select_related("qr", "payment")[:CLAIMS_SHOWN])
    timeline, timeline_end = _timeline(order)
    return render(
        request,
        "orders/public.html",
        {
            "order": order,
            "items": items,
            "timeline": timeline,
            "timeline_end": timeline_end,
            "shipments": list(order.shipments.all()),
            "returns": returns,
            "cancellation": cancellation,
            "can_return": can_request_return(order),
            "return_deadline": return_deadline_for(order),
            "is_new": bool(request.GET.get("new")),
            "show_telegram": not order.customer.telegram_id,
            "awaiting_confirmation": order.status == Order.Status.AWAITING_CONFIRMATION,
            # "Boshqa summa": faqat oldindan to'lov, hali hech narsa to'lanmagan va xabar yuborilmagan
            "can_change_advance": bool(due and due.is_advance and advance_is_open(order)),
            "awaiting_advance": order.status == Order.Status.AWAITING_ADVANCE,
            "due": due,
            # QR rasmi borlar — kod bo'lib, faqat kartalar — nusxalanadigan qator bo'lib chiqadi
            "qrs": [qr for qr in qrs if qr.image],
            "cards": [qr for qr in qrs if not qr.image],
            "claim_form": claim_form if due else None,
            "claims": claims,
            "pending_claims": [c for c in claims if c.status == PaymentClaim.Status.PENDING],
        },
        status=status,
    )


@never_cache
def public(request, token):
    return _render_public(request, _get_order(token))


@never_cache
@require_POST
def advance_amount(request, token):
    """Mijoz: oldindan to'lov uchun boshqa summa (eng kam summadan jamigacha). Bo'sh — eng kam summa."""
    order = _get_order(token)
    raw = (request.POST.get("advance_amount") or "").strip()
    try:
        order = set_requested_advance(order, parse_amount(raw) if raw else order.advance_amount)
    except ValidationError as exc:
        for msg in exc.messages:
            messages.error(request, msg)
    else:
        messages.success(request, _("Amount to pay: %(amount)s so'm.") % {"amount": format_amount(order.planned_advance)})
    return redirect(order.get_public_url() + "#pay")


def _claim_error(request, order, form, status=400):
    """"To'ladim" shakli xato bilan: sahifa qayta chiziladi, xato toasti chiqadi (shakl manzili #pay-form —
    brauzer shaklga tushadi, payment.js birinchi xato maydonga fokus qiladi)."""
    messages.error(request, _("The payment report was not sent. Please correct the errors in the form."))
    return _render_public(request, order, form, status=status)


@never_cache
@require_POST
def payment_claim(request, token):
    """Mijoz: "To'ladim" — summa, ilova va chek. To'lov menejer tasdiqlagandan keyin hisobga olinadi."""
    order = _get_order(token)
    if payment_due(order) is None:
        messages.info(request, _("No payment is expected for this order right now."))
        return redirect(order.get_public_url())
    ip = client_ip(request)
    order_key, ip_key = f"payclaim:{order.pk}:{ip}", f"payclaim-ip:{ip}"
    form = _claim_form(order, request.POST, request.FILES)
    if rate_limited(order_key, CLAIM_RATE_LIMIT, CLAIM_WINDOW, increment=False) or rate_limited(
        ip_key, CLAIM_IP_RATE_LIMIT, CLAIM_WINDOW, increment=False
    ):
        form.is_valid()
        form.add_error(None, _("Too many attempts. Please try again later."))
        return _claim_error(request, order, form, status=429)
    if not form.is_valid():
        return _claim_error(request, order, form)
    hit(order_key, CLAIM_WINDOW)
    hit(ip_key, CLAIM_WINDOW)
    cd = form.cleaned_data
    try:
        create_payment_claim(order, cd["amount"], qr=cd["app"], receipt=cd.get("receipt"), comment=cd["comment"])
    except ValidationError as exc:
        if any(e.code == "duplicate" for e in exc.error_list):
            # Ikki marta bosilgan / sahifa qayta yuborilgan — birinchi xabar allaqachon qabul qilingan
            messages.info(request, exc.messages[0])
            return redirect(order.get_public_url() + "#pay")
        for msg in exc.messages:
            form.add_error(None, msg)
        return _claim_error(request, order, form)
    messages.success(
        request,
        _("Thank you! We have received your payment report. The manager will check it and confirm the payment."),
    )
    return redirect(order.get_public_url() + "#pay")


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
