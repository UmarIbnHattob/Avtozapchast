"""Menejer paneli: statik QR orqali to'lov.

- Mijozning "To'ladim" xabarlari (chek bilan): ro'yxat, tasdiqlash, rad etish — barcha xodimlar.
- To'lov QR kodlari (Click, Payme, Uzum, bank): yuklash va boshqarish — barcha xodimlar; har bir o'zgarish haqida egaga xabar boradi.
Biznes qoidalari `apps.orders.payments` va `record_payment` / `confirm_advance` servislarida.
"""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.core.utils import format_amount
from apps.notifications.payment_watch import watch_payment_details
from apps.orders import payments as payment_services
from apps.orders.models import Order, PaymentClaim, PaymentQR

from .payment_forms import ClaimConfirmForm, ClaimRejectForm, PaymentQRForm
from .permissions import admin_required, staff_required
from .views import _error_messages, _form_errors


def _claim_redirect(request, claim):
    """Amaldan keyin: kutilayotgan to'lovlar ro'yxatidan kelgan bo'lsa — o'sha yerga, aks holda buyurtmaga."""
    if request.POST.get("next") == "list":
        return redirect("manager:payment_claims")
    return redirect(reverse("manager:order", kwargs={"pk": claim.order_id}) + "#payments")


@staff_required
def claim_list(request):
    claims = (
        PaymentClaim.objects.filter(status=PaymentClaim.Status.PENDING)
        .select_related("order", "order__customer", "qr")
        .order_by("created_at")
    )
    return render(request, "manager/payment_claims.html", {
        "claims": claims,
        "confirm_form": ClaimConfirmForm(),
        "reject_form": ClaimRejectForm(),
        "nav": "orders",
    })


@staff_required
@require_POST
def claim_confirm(request, pk):
    claim = get_object_or_404(PaymentClaim.objects.select_related("order"), pk=pk)
    form = ClaimConfirmForm(request.POST)
    if not form.is_valid():
        _form_errors(request, form)
        return _claim_redirect(request, claim)
    data = form.cleaned_data
    try:
        payment = payment_services.confirm_payment_claim(
            claim, user=request.user, amount=data["amount"], allow_overpayment=data["allow_overpayment"],
        )
    except ValidationError as exc:
        _error_messages(request, exc)
        return _claim_redirect(request, claim)
    messages.success(request, _("Payment confirmed: %(amount)s so'm. The customer has been notified.") % {
        "amount": format_amount(payment.amount)})
    order = Order.objects.get(pk=claim.order_id)
    if order.status == Order.Status.AWAITING_ADVANCE:
        if order.advance_due > 0:
            messages.info(request, _("Advance still due: %(amount)s so'm.") % {
                "amount": format_amount(order.advance_due)})
        elif data["confirm_advance"]:
            try:
                order = payment_services.confirm_advance_if_covered(order, user=request.user)
            except ValidationError as exc:
                _error_messages(request, exc)
            else:
                if order is not None:
                    messages.success(request, _("Advance payment confirmed. Expected: %(from)s – %(to)s.") % {
                        "from": order.expected_from.strftime("%d.%m.%Y"),
                        "to": order.expected_to.strftime("%d.%m.%Y"),
                    })
        else:
            messages.info(request, _("The advance is paid in full — confirm the advance payment to start the order."))
    return _claim_redirect(request, claim)


@staff_required
@require_POST
def claim_reject(request, pk):
    claim = get_object_or_404(PaymentClaim.objects.select_related("order"), pk=pk)
    form = ClaimRejectForm(request.POST)
    if not form.is_valid():
        _form_errors(request, form)
        return _claim_redirect(request, claim)
    try:
        payment_services.reject_payment_claim(claim, form.cleaned_data["reason"], user=request.user)
    except ValidationError as exc:
        _error_messages(request, exc)
    else:
        messages.success(request, _("Payment report rejected. The customer has been notified."))
    return _claim_redirect(request, claim)


# --- To'lov QR kodlari va kartalar ----------------------------------------------------


@admin_required
def qr_list(request):
    form = PaymentQRForm(request.POST or None, request.FILES or None)
    if request.method == "POST":
        if form.is_valid():
            with watch_payment_details(request.user):
                qr = form.save()
            messages.success(request, _("“%(title)s” added.") % {"title": qr.title})
            return redirect("manager:payment_qrs")
        _form_errors(request, form)
    return render(request, "manager/payment_qrs.html", {
        "qrs": PaymentQR.objects.all(),
        "form": form,
        "nav": "more",
    }, status=400 if form.is_bound and form.errors else 200)


@admin_required
def qr_edit(request, pk):
    qr = get_object_or_404(PaymentQR, pk=pk)
    # Shakl alohida nusxa bilan ishlaydi: xato bo'lsa sahifadagi sarlavha va rasm o'zgarmasin
    form = PaymentQRForm(request.POST or None, request.FILES or None, instance=PaymentQR.objects.get(pk=pk))
    if request.method == "POST":
        if form.is_valid():
            with watch_payment_details(request.user):
                form.save()
            messages.success(request, _("Payment details saved."))
            return redirect("manager:payment_qrs")
        _form_errors(request, form)
    return render(request, "manager/payment_qr_form.html", {
        "qr": qr,
        "form": form,
        "nav": "more",
    }, status=400 if form.is_bound and form.errors else 200)


@admin_required
@require_POST
def qr_delete(request, pk):
    qr = get_object_or_404(PaymentQR, pk=pk)
    name, storage = qr.image.name, qr.image.storage
    title = qr.title
    with watch_payment_details(request.user):
        qr.delete()  # mijoz xabarlarida QR bog'lanishi bo'shatiladi (to'lov usuli saqlanib qoladi)
    if name:
        storage.delete(name)
    messages.success(request, _("“%(title)s” deleted.") % {"title": title})
    return redirect("manager:payment_qrs")
