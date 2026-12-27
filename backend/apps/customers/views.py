"""Mijoz kirishi (Telegram yoki SMS kod), shaxsiy kabinet va garaj."""

import json
import logging
from functools import wraps
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.http import Http404, HttpResponse, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from apps.notifications import sms
from apps.telegram_app.utils import is_mini_app, mini_app_login_url
from apps.vehicles.models import Make, VehicleModel

from .forms import CodeForm, GarageVehicleForm, PhoneForm, ProfileForm
from .middleware import login_customer, logout_customer
from .models import Customer, GarageVehicle, PhoneLoginCode, TelegramLoginToken
from .security import client_ip, current_customer, rate_limited, safe_next_url

logger = logging.getLogger(__name__)

SESSION_TG_TOKEN = "login_tg_token"
SESSION_PHONE = "login_phone"
SESSION_NEXT = "login_next"
MAX_GARAGE = 20


def customer_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.customer:
            return redirect(reverse("customers:login") + "?" + urlencode({"next": request.get_full_path()}))
        return view(request, *args, **kwargs)

    return wrapper


def _next_url(request):
    return request.session.get(SESSION_NEXT) or reverse("customers:cabinet")


def _telegram_token(request):
    """Sessiyaga bog'langan amal qiluvchi Telegram kirish tokeni (yo'q bo'lsa yaratiladi)."""
    if not settings.TELEGRAM_BOT_USERNAME:
        return None
    value = request.session.get(SESSION_TG_TOKEN)
    token = TelegramLoginToken.objects.filter(token=value).first() if value else None
    if token is None or token.used_at or token.is_expired:
        token = TelegramLoginToken.issue()
        request.session[SESSION_TG_TOKEN] = token.token
    return token


def _render_login(request, phone_form=None, code_form=None, status=200, tg_code_form=None):
    token = _telegram_token(request)
    phone = request.session.get(SESSION_PHONE)
    # Bot kontaktni tasdiqlagan: endi botdagi bir martalik kodni shu sahifada kiritish kerak
    tg_confirmed = bool(token and token.confirmed_at and token.customer_id)
    return render(
        request,
        "customers/login.html",
        {
            "tg_token": token,
            "tg_link": f"https://t.me/{settings.TELEGRAM_BOT_USERNAME}?start=login_{token.token}" if token else "",
            "tg_confirmed": tg_confirmed,
            "tg_code_form": tg_code_form or CodeForm(prefix="tg"),
            "phone_form": phone_form or PhoneForm(initial={"phone": phone or ""}),
            "code_form": code_form or CodeForm(),
            "code_phone": phone,
            "next": request.session.get(SESSION_NEXT, ""),
        },
        status=status,
    )


@never_cache
def login(request):
    if request.customer:
        return redirect(safe_next_url(request, reverse("customers:cabinet")))
    if is_mini_app(request):
        # Telegram Mini App ichida: oddiy kirish sahifasi o'rniga "Raqamni ulashish" qadami (kodsiz)
        return redirect(mini_app_login_url(safe_next_url(request, "")))
    if "next" in request.GET:
        request.session[SESSION_NEXT] = safe_next_url(request, reverse("customers:cabinet"))
    return _render_login(request)


@never_cache
@require_GET
def telegram_poll(request, token):
    """HTMX har 2 soniyada so'raydi: bot kontaktni tasdiqlaganmi.

    Tasdiqlangan bo'lsa ham mijoz darhol kiritilmaydi: sahifa qayta yuklanadi va bot bergan
    bir martalik kodni kiritish shakli ko'rsatiladi (fishingdan himoya — begona odam havolani bosib
    yuborgan bo'lsa, kod uning Telegramida qoladi va hujumchining brauzeri kira olmaydi).
    """
    if request.session.get(SESSION_TG_TOKEN) != token:
        return HttpResponse(status=404)
    obj = TelegramLoginToken.objects.filter(token=token).first()
    if obj is None:
        return HttpResponse(status=404)
    if obj.used_at or obj.is_expired:
        return render(request, "customers/_telegram_poll.html", {"state": "expired"}, status=200)
    if obj.confirmed_at and obj.customer_id:
        target = reverse("customers:login")
        if request.headers.get("HX-Request"):
            response = HttpResponse("")
            response["HX-Redirect"] = target
            return response
        return redirect(target)
    if not request.headers.get("HX-Request"):
        # JS o'chiq: foydalanuvchi "Tasdiqladim" havolasini bosgan, lekin bot hali tasdiqlamagan
        messages.info(request, _("We have not received the confirmation from Telegram yet. Please try again."))
        return redirect("customers:login")
    return render(request, "customers/_telegram_poll.html", {"state": "waiting", "token": obj.token})


@never_cache
@require_POST
def telegram_verify(request, token):
    """Botdagi bir martalik kod bilan Telegram orqali kirishni yakunlash (token shu brauzer sessiyasiga bog'liq)."""
    if request.session.get(SESSION_TG_TOKEN) != token:
        return HttpResponse(status=404)
    form = CodeForm(request.POST, prefix="tg")
    if not form.is_valid():
        return _render_login(request, tg_code_form=form, status=400)
    if rate_limited(f"tgverify:ip:{client_ip(request)}", 30, 3600):
        form.add_error(None, _("Too many attempts. Please try again later."))
        return _render_login(request, tg_code_form=form, status=429)
    with transaction.atomic():
        obj = TelegramLoginToken.objects.select_for_update().filter(token=token).first()
        if obj is None or not obj.confirmed_at or not obj.customer_id:
            return redirect("customers:login")
        ok = obj.verify_code(form.cleaned_data["code"])
        exhausted = not ok and (
            obj.is_expired
            or obj.used_at
            or not obj.code_hash
            or obj.code_attempts >= TelegramLoginToken.MAX_CODE_ATTEMPTS
        )
        if exhausted and not obj.used_at:
            # Urinishlar tugadi: token yopiladi, keyingi sahifada yangi token beriladi
            obj.used_at = timezone.now()
            obj.save(update_fields=["used_at"])
    if not ok:
        if exhausted:
            request.session.pop(SESSION_TG_TOKEN, None)
            messages.error(request, _("The code has expired or too many attempts were made. Request a new code."))
            return redirect("customers:login")
        form.add_error("code", _("Wrong code."))
        return _render_login(request, tg_code_form=form, status=400)
    target = _next_url(request)
    login_customer(request, obj.customer)
    for key in (SESSION_TG_TOKEN, SESSION_NEXT):
        request.session.pop(key, None)
    messages.success(request, _("You are logged in."))
    return redirect(target)


def _deliver_code(phone: str, code: str) -> bool:
    """Kodni Telegram yoki SMS orqali yuboradi.

    Telegram'ga faqat tasdiqlangan bog'lanish bo'lsa (mijoz shu telefonni botda Telegram kontakti bilan
    ulashgan): qo'lda yozilgan telefon orqali bog'langan akkauntga kirish kodi hech qachon yuborilmaydi.
    """
    from apps.notifications import tasks

    text = _("Your autozapchast.uz login code: %(code)s. Do not share it with anyone.") % {"code": code}
    customer = Customer.objects.filter(
        phone=phone, telegram_id__isnull=False, telegram_verified_at__isnull=False
    ).first()
    if customer and settings.TELEGRAM_BOT_TOKEN:
        tasks.send_telegram.delay(customer.telegram_id, text)
        return True
    if sms.is_configured():
        tasks.send_sms.delay(phone, text)
        return True
    if settings.DEBUG:
        # Ishlab chiqish rejimi: kod faqat logga yoziladi (console backend)
        sms.ConsoleBackend().send(phone, text)
        return True
    return False


@never_cache
@require_POST
def send_code(request):
    form = PhoneForm(request.POST)
    if not form.is_valid():
        return _render_login(request, phone_form=form, status=400)
    phone = form.cleaned_data["phone"]
    ip = client_ip(request)
    if (
        rate_limited(f"code:ip:{ip}", 20, 3600, increment=False)
        or rate_limited(f"code:hour:{phone}", 5, 3600, increment=False)
    ):
        form.add_error(None, _("Too many codes requested. Please try again later or log in with Telegram."))
        return _render_login(request, phone_form=form, status=429)
    if rate_limited(f"code:min:{phone}", 1, 60, increment=False):
        form.add_error(None, _("A code was sent less than a minute ago. Please wait a little."))
        return _render_login(request, phone_form=form, status=429)
    code_obj, code = PhoneLoginCode.issue(phone)
    if not _deliver_code(phone, code):
        code_obj.delete()
        form.add_error(
            None, _("SMS login is not available yet. Please log in with Telegram — it is fast and free.")
        )
        return _render_login(request, phone_form=form, status=503)
    for key, limit, window in ((f"code:ip:{ip}", 20, 3600), (f"code:hour:{phone}", 5, 3600), (f"code:min:{phone}", 1, 60)):
        rate_limited(key, limit, window)
    request.session[SESSION_PHONE] = phone
    request.session["login_consent"] = True
    messages.info(request, _("We have sent a 6-digit code. Enter it below."))
    return redirect("customers:login")


@never_cache
@require_POST
def verify_code(request):
    phone = request.session.get(SESSION_PHONE)
    if not phone:
        return redirect("customers:login")
    form = CodeForm(request.POST)
    if not form.is_valid():
        return _render_login(request, code_form=form, status=400)
    if rate_limited(f"verify:ip:{client_ip(request)}", 30, 3600):
        form.add_error(None, _("Too many attempts. Please try again later."))
        return _render_login(request, code_form=form, status=429)
    code_obj = PhoneLoginCode.objects.filter(phone=phone, used_at__isnull=True).order_by("-created_at").first()
    if code_obj is None or not code_obj.verify(form.cleaned_data["code"]):
        if code_obj is not None and (code_obj.is_expired or code_obj.attempts >= PhoneLoginCode.MAX_ATTEMPTS):
            form.add_error(None, _("The code has expired or too many attempts were made. Request a new code."))
        else:
            form.add_error("code", _("Wrong code."))
        return _render_login(request, code_form=form, status=400)
    customer = Customer.objects.filter(phone=phone).first()
    if customer is None:
        customer = Customer.objects.create(phone=phone, language=get_language() or "uz")
    if request.session.get("login_consent") and not customer.consent_at:
        customer.consent_at = timezone.now()
        customer.save(update_fields=["consent_at"])
    target = _next_url(request)
    login_customer(request, customer)
    for key in (SESSION_PHONE, SESSION_NEXT, SESSION_TG_TOKEN, "login_consent"):
        request.session.pop(key, None)
    messages.success(request, _("You are logged in."))
    return redirect(target)


@never_cache
@require_POST
def change_phone(request):
    request.session.pop(SESSION_PHONE, None)
    return redirect("customers:login")


@require_POST
def logout(request):
    logout_customer(request)
    messages.info(request, _("You have logged out."))
    return redirect("pages:home")


def _cabinet_orders(customer):
    """Kabinetdagi buyurtmalar: summa tarkibi (tovar / olib kelish / viloyatga yetkazish) va to'langan / qolgan
    summa — to'lovlar bitta so'rovda (har bir buyurtma uchun alohida so'rovsiz)."""
    from django.db.models import BigIntegerField, OuterRef, Subquery, Sum, Value
    from django.db.models.functions import Coalesce

    from apps.orders.models import Order, Payment

    paid = (
        Payment.objects.filter(
            order=OuterRef("pk"), status=Payment.Status.CONFIRMED,
            kind__in=[Payment.Kind.ADVANCE, Payment.Kind.REMAINING],
        ).values("order").annotate(s=Sum("amount")).values("s")
    )
    orders = list(
        customer.orders.annotate(paid_sum=Coalesce(Subquery(paid), Value(0), output_field=BigIntegerField()))[:50]
    )
    for order in orders:
        active = order.status not in (Order.Status.COMPLETED, Order.Status.CANCELLED, Order.Status.RETURNED)
        order.due_now = max(0, order.total - order.paid_sum) if active else 0
        # Oldindan to'lov kutilayotganda mijozga hozir to'lanadigan summa ko'rsatiladi (butun qarz emas)
        order.advance_now = (
            max(0, order.advance_amount - order.paid_sum) if order.status == Order.Status.AWAITING_ADVANCE else 0
        )
    return orders


@never_cache
@customer_required
def cabinet(request):
    customer = current_customer(request)
    if request.method == "POST":
        form = ProfileForm(request.POST, instance=customer)
        if form.is_valid():
            form.save()
            messages.success(request, _("Profile saved."))
            return redirect("customers:cabinet")
    else:
        form = ProfileForm(instance=customer)
    orders = _cabinet_orders(customer)
    return render(
        request,
        "customers/cabinet.html",
        {
            "form": form,
            "customer": customer,
            "inquiries": customer.inquiries.select_related("make", "model").prefetch_related("items")[:50],
            "orders": orders,
            # Kabinet tepasidagi "faol buyurtma" kartasi (faqat ko'rinish uchun): eng so'nggi faol buyurtma
            "active_order": next((o for o in orders if o.is_active), None),
            "garage_count": customer.garage.count(),
        },
        status=400 if form.is_bound and form.errors else 200,
    )


@never_cache
def garage(request):
    customer = current_customer(request)
    form = GarageVehicleForm()
    status = 200
    if request.method == "POST":
        if not customer:
            messages.info(request, _("Log in to keep your garage on all devices."))
            return redirect("customers:garage")
        action = request.POST.get("action")
        if action == "add":
            form = GarageVehicleForm(request.POST)
            if form.is_valid():
                if customer.garage.count() >= MAX_GARAGE:
                    messages.error(request, _("The garage can hold at most %(n)s vehicles.") % {"n": MAX_GARAGE})
                    return redirect("customers:garage")
                cd = form.cleaned_data
                model = cd.get("model")
                vehicle = GarageVehicle.objects.create(
                    customer=customer,
                    title=cd.get("title", ""),
                    make=cd["make"],
                    model=model,
                    vehicle_type=model.vehicle_type if model else None,
                    year=cd.get("year"),
                    vin=cd.get("vin", ""),
                )
                _set_primary(customer, vehicle)
                messages.success(request, _("Vehicle added and selected."))
                return redirect("customers:garage")
            status = 400
        elif action in ("select", "delete"):
            vehicle_id = request.POST.get("vehicle", "")
            if not vehicle_id.isdigit():
                raise Http404
            vehicle = get_object_or_404(GarageVehicle, pk=int(vehicle_id), customer=customer)
            if action == "select":
                _set_primary(customer, vehicle)
                messages.success(request, _("Selected: %(name)s") % {"name": vehicle.display_name})
            else:
                was_primary = vehicle.is_primary
                vehicle.delete()
                if was_primary:
                    nxt = customer.garage.first()
                    if nxt:
                        _set_primary(customer, nxt)
                messages.success(request, _("Vehicle removed."))
            return redirect(safe_next_url(request, reverse("customers:garage")))
        elif action == "clear":
            customer.garage.update(is_primary=False)
            messages.info(request, _("Filter by vehicle is turned off. All parts are shown."))
            return redirect(safe_next_url(request, reverse("customers:garage")))
        else:
            return HttpResponseBadRequest("bad action")
    vehicles = list(customer.garage.select_related("make", "model")) if customer else []
    return render(request, "customers/garage.html", {"form": form, "vehicles": vehicles}, status=status)


def _set_primary(customer, vehicle):
    customer.garage.exclude(pk=vehicle.pk).update(is_primary=False)
    if not vehicle.is_primary:
        vehicle.is_primary = True
        vehicle.save(update_fields=["is_primary"])


@require_POST
def garage_sync(request):
    """Kirgandan keyin brauzerdagi (localStorage) garajni serverga ko'chiradi. JSON qabul qiladi."""
    customer = current_customer(request)
    if not customer:
        return JsonResponse({"ok": False, "error": "login required"}, status=403)
    try:
        payload = json.loads(request.body.decode() or "{}")
        vehicles = payload.get("vehicles") or []
        active = payload.get("active")
        if not isinstance(vehicles, list):
            raise ValueError
    except (ValueError, UnicodeDecodeError, AttributeError):
        return JsonResponse({"ok": False, "error": "bad json"}, status=400)
    added = 0
    stored_ids = []
    for raw in vehicles[:MAX_GARAGE]:
        if not isinstance(raw, dict):
            continue
        form = GarageVehicleForm(
            {
                "make": _scalar(raw.get("make")),
                "model": _scalar(raw.get("model")),
                "year": _scalar(raw.get("year")),
                "vin": _scalar(raw.get("vin")),
                "title": _scalar(raw.get("title"))[:150] if raw.get("custom") else "",
            },
            allow_vin_only=True,
        )
        if not form.is_valid():
            continue
        cd = form.cleaned_data
        duplicate = customer.garage.filter(
            make=cd.get("make"), model=cd.get("model"), year=cd.get("year"), vin=cd.get("vin", "")
        ).first()
        if duplicate:
            vehicle = duplicate
        else:
            if customer.garage.count() >= MAX_GARAGE:
                break
            model = cd.get("model")
            vehicle = GarageVehicle.objects.create(
                customer=customer,
                title=cd.get("title", ""),
                make=cd.get("make"),
                model=model,
                vehicle_type=model.vehicle_type if model else None,
                year=cd.get("year"),
                vin=cd.get("vin", ""),
            )
            added += 1
        if raw.get("id") is not None:
            stored_ids.append(_scalar(raw.get("id")))
        if active is not None and str(raw.get("id")) == str(active):
            _set_primary(customer, vehicle)
    if not customer.garage.filter(is_primary=True).exists():
        first = customer.garage.first()
        if first:
            _set_primary(customer, first)
    # Mijoz brauzeri faqat serverga tushgan yozuvlarni o'chiradi (qolganlari yo'qolib ketmasin)
    return JsonResponse({"ok": True, "added": added, "count": customer.garage.count(), "stored": stored_ids})


def _scalar(value) -> str:
    """JSON qiymatini shakl uchun satrga: faqat satr va son qabul qilinadi (lug'at/ro'yxat → bo'sh)."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return ""
    return str(value)


@require_GET
def models_options(request):
    """HTMX: tanlangan marka modellari <option> ro'yxati."""
    make_id = request.GET.get("make", "")
    models = VehicleModel.objects.none()
    if make_id.isdigit():
        models = VehicleModel.objects.filter(make_id=make_id, is_active=True).order_by("name")
        type_id = request.GET.get("vehicle_type", "")
        if type_id.isdigit():
            typed = models.filter(vehicle_type_id=type_id)
            if typed.exists():
                models = typed
    selected = request.GET.get("model", "")
    return render(request, "customers/_model_options.html", {"models": models, "selected": selected})


@require_GET
def makes_options(request):
    """HTMX: transport turi bo'yicha markalar <option> ro'yxati."""
    makes = Make.objects.filter(is_active=True)
    type_id = request.GET.get("vehicle_type", "")
    if type_id.isdigit():
        makes = makes.filter(vehicle_types__id=type_id).distinct()
    return render(
        request, "customers/_make_options.html", {"makes": makes, "selected": request.GET.get("make", "")}
    )
