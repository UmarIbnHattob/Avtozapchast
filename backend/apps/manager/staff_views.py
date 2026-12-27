"""Xodimlar (faqat sayt egasi) va biznes sozlamalari (ega va adminlar) sahifalari."""

from django.contrib import messages
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.db import transaction
from django.db.models import Case, IntegerField, Value, When
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.cache import add_never_cache_headers
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.core.models import BusinessSettings
from apps.notifications.payment_watch import watch_payment_details

from .permissions import admin_required, owner_required
from .staff_forms import (
    BusinessSettingsForm,
    PasswordSetForm,
    StaffCreateForm,
    StaffEditForm,
    generate_password,
)

User = get_user_model()

# Yangi parol sessiyada faqat bir marta ko'rsatish uchun saqlanadi
NEW_PASSWORD_SESSION_KEY = "manager:new_staff_password"


def _form_errors(request, form):
    for field, errors in form.errors.items():
        label = form.fields[field].label if field in form.fields and form.fields[field].label else ""
        for error in errors:
            messages.error(request, f"{label}: {error}" if label else error)


def _remember_password(request, user, password):
    request.session[NEW_PASSWORD_SESSION_KEY] = {"pk": user.pk, "password": password}


# --- Xodimlar ---------------------------------------------------------------------------------------


@owner_required
def staff_list(request):
    order = Case(
        When(role=User.Role.OWNER, then=Value(0)), When(role=User.Role.ADMIN, then=Value(1)), default=Value(2),
        output_field=IntegerField(),
    )
    staff = User.objects.annotate(role_order=order).order_by("-is_active", "role_order", "first_name", "username")
    return render(request, "manager/staff_list.html", {"staff": staff, "nav": "more"})


@owner_required
def staff_add(request):
    form = StaffCreateForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            with transaction.atomic():
                user = form.save()
            messages.success(request, _("Staff member added: %(name)s.") % {"name": user})
            if form.generated_password:
                _remember_password(request, user, form.generated_password)
                return redirect("manager:staff_password_shown", pk=user.pk)
            return redirect("manager:staff")
        _form_errors(request, form)
    return render(request, "manager/staff_form.html", {"form": form, "nav": "more"})


@owner_required
def staff_edit(request, pk):
    member = get_object_or_404(User, pk=pk)
    form = StaffEditForm(request.POST or None, instance=member)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, _("Changes saved."))
            return redirect("manager:staff")
        _form_errors(request, form)
    return render(request, "manager/staff_form.html", {
        "form": form, "member": member, "password_form": PasswordSetForm(user=member), "nav": "more",
    })


@owner_required
@require_POST
def staff_toggle_active(request, pk):
    member = get_object_or_404(User, pk=pk)
    if member.is_owner:
        messages.error(request, _("The owner account cannot be deactivated."))
        return redirect("manager:staff_edit", pk=member.pk)
    member.is_active = not member.is_active
    member.save(update_fields=["is_active"])
    if member.is_active:
        messages.success(request, _("Access restored: %(name)s.") % {"name": member})
    else:
        messages.success(request, _("Access blocked: %(name)s. The account and its history are kept.") % {
            "name": member})
    return redirect("manager:staff")


@owner_required
@require_POST
def staff_password(request, pk):
    member = get_object_or_404(User, pk=pk)
    form = PasswordSetForm(request.POST, user=member)
    if not form.is_valid():
        _form_errors(request, form)
        return redirect("manager:staff_edit", pk=member.pk)
    password = form.cleaned_data["password"]
    generated = not password
    if generated:
        password = generate_password(member)
    member.set_password(password)
    member.save(update_fields=["password"])
    if member.pk == request.user.pk:
        update_session_auth_hash(request, member)  # ega o'z parolini almashtirsa — chiqib ketmasin
    messages.success(request, _("Password changed: %(name)s.") % {"name": member})
    if generated:
        _remember_password(request, member, password)
        return redirect("manager:staff_password_shown", pk=member.pk)
    return redirect("manager:staff_edit", pk=member.pk)


@owner_required
def staff_password_shown(request, pk):
    """Yangi parolni bir marta ko'rsatadi (sahifa yangilansa — endi ko'rinmaydi)."""
    data = request.session.pop(NEW_PASSWORD_SESSION_KEY, None)
    if not data or data.get("pk") != pk:
        messages.info(request, _("The password is shown only once. Reset it again if needed."))
        return redirect("manager:staff")
    member = get_object_or_404(User, pk=pk)
    response = render(request, "manager/staff_password.html", {
        "member": member, "password": data["password"], "nav": "more",
        "login_url": request.build_absolute_uri(reverse("manager:login")),
    })
    add_never_cache_headers(response)
    return response


# --- Biznes sozlamalari -------------------------------------------------------------------------------


@admin_required
def business_settings(request):
    # Keshdagi nusxa emas — bazadagi yangi yozuv (shaklda yo'q maydonlar eskirgan qiymat bilan yozilmasin)
    instance, _created = BusinessSettings.objects.get_or_create(pk=1)
    form = BusinessSettingsForm(request.POST or None, instance=instance)
    if request.method == "POST":
        if form.is_valid():
            with watch_payment_details(request.user):  # to'lov ko'rsatmalari o'zgarsa — egaga xabar
                form.save()  # save() keshni tozalaydi
            messages.success(request, _("Settings saved."))
            return redirect("manager:settings")
        _form_errors(request, form)
    return render(request, "manager/settings.html", {"form": form, "nav": "more"})
