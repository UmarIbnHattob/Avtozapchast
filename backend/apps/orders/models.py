"""Buyurtmalar, to'lovlar, jo'natish, bekor qilish va qaytarish."""

import re
import secrets

from django.conf import settings
from django.db import models
from django.db.models import Sum
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

from apps.catalog.models import Part
from apps.core.models import Counter, Region
from apps.core.utils import PrivateUploadPath, private_storage, validate_image_size
from apps.customers.models import Customer
from apps.inquiries.models import Inquiry, Quote, ShippingMethod


def new_token() -> str:
    return secrets.token_urlsafe(18)


class Order(models.Model):
    class Status(models.TextChoices):
        # Mijoz variantlarni tanlab yubordi; menejer tekshirib, oldindan to'lov foizini tasdiqlaydi
        AWAITING_CONFIRMATION = "to_confirm", _("Awaiting manager confirmation")
        AWAITING_ADVANCE = "awaiting_advance", _("Awaiting advance payment")
        ADVANCE_RECEIVED = "advance_received", _("Advance payment received")
        ORDERED_ABROAD = "ordered_abroad", _("Ordered abroad")
        IN_TRANSIT = "in_transit", _("On the way")
        AT_CUSTOMS = "at_customs", _("At customs")
        ARRIVED = "arrived", _("Arrived in Uzbekistan")
        SHIPPED_TO_REGION = "shipped", _("Sent to the region")
        READY_FOR_PICKUP = "ready_for_pickup", _("Ready for pickup")
        COMPLETED = "completed", _("Completed")
        CANCELLED = "cancelled", _("Cancelled")
        RETURNED = "returned", _("Returned")

    # Ruxsat etilgan o'tishlar (menejer paneli shu ro'yxat bo'yicha tugma ko'rsatadi).
    # Bekor qilish va qaytarish alohida hisob-kitob orqali bajariladi.
    TRANSITIONS = {
        Status.AWAITING_CONFIRMATION: [Status.AWAITING_ADVANCE],
        Status.AWAITING_ADVANCE: [Status.ADVANCE_RECEIVED],
        Status.ADVANCE_RECEIVED: [Status.ORDERED_ABROAD],
        Status.ORDERED_ABROAD: [Status.IN_TRANSIT, Status.AT_CUSTOMS, Status.ARRIVED],
        Status.IN_TRANSIT: [Status.AT_CUSTOMS, Status.ARRIVED],
        Status.AT_CUSTOMS: [Status.ARRIVED],
        Status.ARRIVED: [Status.SHIPPED_TO_REGION, Status.READY_FOR_PICKUP],
        Status.SHIPPED_TO_REGION: [Status.COMPLETED],
        Status.READY_FOR_PICKUP: [Status.COMPLETED, Status.SHIPPED_TO_REGION],
        Status.COMPLETED: [],
        Status.CANCELLED: [],
        Status.RETURNED: [],
    }
    # Mijozga xabar yuborilmaydigan holatlar (docs/03, 3.4-jadval)
    SILENT_STATUSES = {Status.COMPLETED}
    CANCELLABLE = {
        Status.AWAITING_CONFIRMATION, Status.AWAITING_ADVANCE, Status.ADVANCE_RECEIVED, Status.ORDERED_ABROAD, Status.IN_TRANSIT,
        Status.AT_CUSTOMS, Status.ARRIVED, Status.SHIPPED_TO_REGION, Status.READY_FOR_PICKUP,
    }
    # Mijoz ko'radigan bosqichlar ketma-ketligi (holat sahifasidagi chiziq uchun)
    TIMELINE = [
        Status.AWAITING_CONFIRMATION, Status.AWAITING_ADVANCE, Status.ADVANCE_RECEIVED, Status.ORDERED_ABROAD, Status.IN_TRANSIT,
        Status.AT_CUSTOMS, Status.ARRIVED, Status.SHIPPED_TO_REGION, Status.COMPLETED,
    ]

    class DeliveryMethod(models.TextChoices):
        TAXI = "taxi", _("By taxi to the region")
        COURIER = "courier", _("By courier")
        PICKUP = "pickup", _("Pickup")

    number = models.CharField(_("number"), max_length=20, unique=True, editable=False)
    token = models.CharField(_("secret link code"), max_length=32, unique=True, default=new_token, editable=False)
    customer = models.ForeignKey(Customer, verbose_name=_("customer"), on_delete=models.PROTECT, related_name="orders")
    inquiry = models.ForeignKey(
        Inquiry, verbose_name=_("request"), on_delete=models.PROTECT, null=True, blank=True, related_name="orders"
    )
    status = models.CharField(
        _("status"), max_length=20, choices=Status.choices, default=Status.AWAITING_ADVANCE, db_index=True
    )

    # Jami = tovar summasi + chet eldan olib kelish + viloyatga yetkazish (har biri alohida summa)
    goods_total = models.BigIntegerField(_("goods total, so'm"), default=0)
    shipping_total = models.BigIntegerField(
        _("shipping from abroad, so'm"), default=0,
        help_text=_("Sum of the shipping prices of the chosen options."),
    )
    delivery_fee = models.BigIntegerField(
        _("delivery to the region, so'm"), default=0,
        help_text=_("Delivery inside Uzbekistan (taxi or courier). Charged separately; the manager enters it."),
    )
    total = models.BigIntegerField(_("total, so'm"), default=0)
    advance_percent = models.PositiveSmallIntegerField(_("advance payment, %"), default=0)
    advance_amount = models.BigIntegerField(_("advance payment, so'm"), default=0)
    # Mijoz "Boshqa summa" orqali tanlagan oldindan to'lov (0 — eng kam summa). Majburiy summa — advance_amount;
    # menejer foizni oshirsa va bu summa undan kam bo'lib qolsa — majburiy summa so'raladi.
    advance_requested = models.BigIntegerField(
        _("advance amount chosen by the customer, so'm"), default=0,
        help_text=_("0 — the customer pays the minimum advance payment."),
    )
    # Buyurtma yaratilgan paytdagi oldindan to'lov qoidalari (chegara, foizlar, ikki belgi). Oldindan to'lov
    # keyin sozlama o'zgarsa ham o'zgarmaydi; qayta hisoblash kerak bo'lsa — faqat shu qoidalar bo'yicha.
    advance_rules = models.JSONField(_("advance payment rules at order time"), default=dict, blank=True, editable=False)

    advance_paid_at = models.DateField(_("advance payment received on"), null=True, blank=True)
    expected_from = models.DateField(_("expected from"), null=True, blank=True)
    expected_to = models.DateField(_("expected by"), null=True, blank=True)

    delivery_method = models.CharField(
        _("delivery method"), max_length=16, choices=DeliveryMethod.choices, default=DeliveryMethod.TAXI
    )
    region = models.ForeignKey(Region, verbose_name=_("region"), on_delete=models.SET_NULL, null=True, blank=True)
    city = models.CharField(_("district / city"), max_length=100, blank=True)
    address = models.CharField(_("address"), max_length=255, blank=True)
    customer_comment = models.CharField(_("customer comment"), max_length=500, blank=True)
    manager_note = models.TextField(_("internal note"), blank=True)
    # Shu buyurtma holati yuboriladigan Telegram chat (so'rovdan meros yoki ord_ havolasi orqali obuna)
    notify_chat_id = models.BigIntegerField(_("Telegram chat for updates"), null=True, blank=True, editable=False)

    handed_over_at = models.DateField(_("handed over to the customer on"), null=True, blank=True)
    created_at = models.DateTimeField(_("created"), default=timezone.now, db_index=True)
    updated_at = models.DateTimeField(_("updated"), auto_now=True)
    closed_at = models.DateTimeField(_("closed"), null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = pgettext_lazy("purchase", "order")  # "tartib" (sort_order) bilan aralashmasin
        verbose_name_plural = _("orders")

    def __str__(self):
        return self.number

    def save(self, *args, **kwargs):
        if not self.number:
            self.number = Counter.next_number("B")
        if self._state.adding and self.notify_chat_id is None and self.inquiry_id:
            # So'rovdan yaratilgan buyurtma: so'rovga obuna bo'lgan chat buyurtma xabarlarini ham oladi
            self.notify_chat_id = Inquiry.objects.filter(pk=self.inquiry_id).values_list(
                "notify_chat_id", flat=True
            ).first()
        super().save(*args, **kwargs)

    def get_public_url(self):
        return reverse("orders:public", kwargs={"token": self.token})

    def get_manager_url(self):
        return reverse("manager:order", kwargs={"pk": self.pk})

    # --- To'lovlar ---
    def _sum(self, kinds):
        return (
            self.payments.filter(kind__in=kinds, status=Payment.Status.CONFIRMED).aggregate(s=Sum("amount"))["s"] or 0
        )

    @property
    def amount_paid(self) -> int:
        """Mijoz to'lagan summa (oldindan + qolgan)."""
        return self._sum([Payment.Kind.ADVANCE, Payment.Kind.REMAINING])

    @property
    def advance_paid(self) -> int:
        return self._sum([Payment.Kind.ADVANCE])

    @property
    def amount_refunded(self) -> int:
        return self._sum([Payment.Kind.REFUND])

    @property
    def balance_due(self) -> int:
        return max(0, self.total - self.amount_paid)

    @property
    def advance_due(self) -> int:
        return max(0, self.advance_amount - self.amount_paid)

    @property
    def planned_advance(self) -> int:
        """Mijoz to'lamoqchi bo'lgan oldindan to'lov: majburiy summadan kam ham, jamidan ko'p ham emas."""
        return min(max(self.advance_amount, self.advance_requested), max(self.total, self.advance_amount))

    def allowed_transitions(self):
        if self.status == self.Status.ADVANCE_RECEIVED and self.is_from_stock:
            # Ombordagi qism chet eldan kelmaydi — to'g'ridan-to'g'ri jo'natiladi yoki olib ketiladi
            return [self.Status.SHIPPED_TO_REGION, self.Status.READY_FOR_PICKUP]
        return [self.Status(s) for s in self.TRANSITIONS.get(self.status, [])]

    @property
    def is_from_stock(self) -> bool:
        """Buyurtmadagi barcha qismlar ombordan. Bittasi ham chet eldan bo'lsa — odatdagi bosqichlar."""
        methods = [item.shipping_method for item in self.items.all()]
        return bool(methods) and all(m == ShippingMethod.STOCK for m in methods)

    @property
    def is_cancellable(self) -> bool:
        return self.status in self.CANCELLABLE

    @property
    def is_active(self) -> bool:
        return self.status not in (self.Status.COMPLETED, self.Status.CANCELLED, self.Status.RETURNED)

    def timeline(self):
        """Mijoz sahifasi uchun: [(holat, nomi, o'tdimi, joriymi)]."""
        steps = list(self.TIMELINE)
        if self.status == self.Status.READY_FOR_PICKUP or self.delivery_method == self.DeliveryMethod.PICKUP:
            steps[steps.index(self.Status.SHIPPED_TO_REGION)] = self.Status.READY_FOR_PICKUP
        # "Bojxonada" bosqichi faqat buyurtma shu holatdan o'tgan bo'lsa ko'rsatiladi
        passed_customs = (
            self.status == self.Status.AT_CUSTOMS
            or self.status_logs.filter(status=self.Status.AT_CUSTOMS).exists()
        )
        if not passed_customs:
            steps.remove(self.Status.AT_CUSTOMS)
        # Menejer tasdig'i bosqichi joriy etilishidan oldingi buyurtmalarda bu qadam bo'lmagan
        if (
            self.status != self.Status.AWAITING_CONFIRMATION
            and not self.status_logs.filter(status=self.Status.AWAITING_CONFIRMATION).exists()
        ):
            steps.remove(self.Status.AWAITING_CONFIRMATION)
        if self.is_from_stock:
            abroad = (self.Status.ORDERED_ABROAD, self.Status.IN_TRANSIT, self.Status.AT_CUSTOMS, self.Status.ARRIVED)
            steps = [s for s in steps if s not in abroad or s == self.status]
        current_index = steps.index(self.status) if self.status in steps else -1
        if self.status in (self.Status.CANCELLED, self.Status.RETURNED):
            current_index = -1
        result = []
        for index, status in enumerate(steps):
            result.append(
                {
                    "status": status,
                    "label": self.Status(status).label,
                    "done": current_index >= 0 and index < current_index,
                    "current": index == current_index,
                }
            )
        return result


class OrderItem(models.Model):
    order = models.ForeignKey(Order, verbose_name=_("order"), on_delete=models.CASCADE, related_name="items")
    quote = models.ForeignKey(Quote, verbose_name=_("price option"), on_delete=models.PROTECT, null=True, blank=True, related_name="order_items")
    part = models.ForeignKey(Part, verbose_name=_("catalogue part"), on_delete=models.SET_NULL, null=True, blank=True, related_name="order_items")
    name = models.CharField(_("name"), max_length=255)
    kind = models.CharField(_("type"), max_length=16, choices=Quote.Kind.choices, default=Quote.Kind.ORIGINAL)
    brand_name = models.CharField(_("brand"), max_length=100, blank=True)
    part_number = models.CharField(_("part number"), max_length=64, blank=True)
    quantity = models.PositiveSmallIntegerField(_("quantity"), default=1)
    price = models.BigIntegerField(_("price (1 pc), so'm"))
    # Qism tannarxi (1 dona). Eski (olib kelish narxi ajratilmagan) buyurtmalarda yetkazish xarajati ham shu yerda.
    cost_uzs = models.BigIntegerField(_("cost (1 pc), so'm"), default=0)
    shipping_method = models.CharField(
        _("shipping method"), max_length=16, choices=ShippingMethod.choices, blank=True, default=""
    )
    shipping_note = models.CharField(_("shipping comment"), max_length=100, blank=True)
    shipping_price = models.BigIntegerField(_("shipping price (all pcs), so'm"), default=0)
    shipping_cost = models.BigIntegerField(_("shipping cost (all pcs), so'm"), default=0)

    class Meta:
        ordering = ["id"]
        verbose_name = _("order item")
        verbose_name_plural = _("order items")

    def __str__(self):
        return f"{self.name} × {self.quantity}"

    @property
    def line_total(self) -> int:
        """Qism narxi × soni (olib kelish narxisiz)."""
        return self.price * self.quantity

    @property
    def customer_total(self) -> int:
        """Qator bo'yicha mijoz summasi: tovar + chet eldan olib kelish."""
        return self.line_total + (self.shipping_price or 0)

    @property
    def shipping_label(self) -> str:
        label = str(self.get_shipping_method_display()) if self.shipping_method else ""
        return " · ".join(x for x in (label, self.shipping_note) if x)

    @property
    def profit(self) -> int:
        """Ichki hisob: qator foydasi (tovar + olib kelish)."""
        return self.customer_total - self.cost_uzs * self.quantity - (self.shipping_cost or 0)

    @property
    def returned_quantity(self) -> int:
        return (
            self.returns.exclude(status=ReturnRequest.Status.REJECTED).aggregate(s=Sum("quantity"))["s"] or 0
        )


class OrderStatusLog(models.Model):
    order = models.ForeignKey(Order, verbose_name=_("order"), on_delete=models.CASCADE, related_name="status_logs")
    status = models.CharField(_("status"), max_length=20, choices=Order.Status.choices)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=_("changed by"), on_delete=models.SET_NULL, null=True, blank=True)
    note = models.CharField(_("comment"), max_length=500, blank=True)
    created_at = models.DateTimeField(_("time"), default=timezone.now)

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name = _("status history")
        verbose_name_plural = _("status history")

    def __str__(self):
        return f"{self.order.number}: {self.get_status_display()}"


class Payment(models.Model):
    class Kind(models.TextChoices):
        ADVANCE = "advance", _("Advance payment")
        REMAINING = "remaining", _("Remaining payment")
        REFUND = "refund", _("Refund")

    class Method(models.TextChoices):
        CASH = "cash", _("Cash")
        CARD_TRANSFER = "card", _("Card transfer")
        PAYME = "payme", "Payme"
        CLICK = "click", "Click"
        UZUM = "uzum", "Uzum"

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        CONFIRMED = "confirmed", _("Confirmed")
        CANCELLED = "cancelled", _("Cancelled")

    order = models.ForeignKey(Order, verbose_name=_("order"), on_delete=models.CASCADE, related_name="payments")
    kind = models.CharField(_("type"), max_length=16, choices=Kind.choices)
    method = models.CharField(_("method"), max_length=16, choices=Method.choices, default=Method.CARD_TRANSFER)
    amount = models.BigIntegerField(_("amount, so'm"))
    status = models.CharField(_("status"), max_length=16, choices=Status.choices, default=Status.CONFIRMED)
    paid_at = models.DateField(_("date"), default=timezone.localdate)
    transaction_id = models.CharField(_("transaction ID"), max_length=100, blank=True)
    fiscal_receipt = models.CharField(_("fiscal receipt"), max_length=255, blank=True)
    note = models.CharField(_("comment"), max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=_("created by"), on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["paid_at", "id"]
        verbose_name = _("payment")
        verbose_name_plural = _("payments")

    def __str__(self):
        return f"{self.order.number}: {self.get_kind_display()} {self.amount}"


class Shipment(models.Model):
    class Method(models.TextChoices):
        TAXI = "taxi", _("Taxi")
        COURIER = "courier", _("Courier")
        PICKUP = "pickup", _("Pickup")

    order = models.ForeignKey(Order, verbose_name=_("order"), on_delete=models.CASCADE, related_name="shipments")
    method = models.CharField(_("method"), max_length=16, choices=Method.choices, default=Method.TAXI)
    carrier_name = models.CharField(_("driver / courier name"), max_length=100, blank=True)
    carrier_phone = models.CharField(_("driver / courier phone"), max_length=20, blank=True)
    vehicle_plate = models.CharField(_("car number"), max_length=20, blank=True)
    sent_at = models.DateTimeField(_("sent at"), default=timezone.now)
    note = models.CharField(_("comment"), max_length=255, blank=True)

    class Meta:
        ordering = ["-sent_at"]
        verbose_name = _("shipment")
        verbose_name_plural = _("shipments")

    def __str__(self):
        return f"{self.order.number}: {self.get_method_display()}"


class OrderCancellation(models.Model):
    """Mijoz voz kechganda: qaytariladigan summa = oldindan to'lov − yo'lkira − tovar summasi × 20%."""

    order = models.OneToOneField(Order, verbose_name=_("order"), on_delete=models.CASCADE, related_name="cancellation")
    reason = models.CharField(_("reason"), max_length=255)
    initiated_by_customer = models.BooleanField(_("customer refused"), default=True)
    advance_paid = models.BigIntegerField(_("advance paid, so'm"), default=0)
    travel_costs = models.BigIntegerField(_("travel costs, so'm"), default=0)
    commission_percent = models.PositiveSmallIntegerField(_("commission, %"), default=0)
    commission_amount = models.BigIntegerField(_("commission, so'm"), default=0)
    refund_amount = models.BigIntegerField(_("amount to refund, so'm"), default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=_("created by"), on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(_("time"), auto_now_add=True)
    refunded_at = models.DateTimeField(_("refunded at"), null=True, blank=True)

    class Meta:
        verbose_name = _("cancellation")
        verbose_name_plural = _("cancellations")

    def __str__(self):
        return f"{self.order.number}: {self.refund_amount}"


class ReturnRequest(models.Model):
    class Reason(models.TextChoices):
        DEFECT = "defect", _("Defective part")
        CUSTOMER_ERROR = "customer_error", _("Bought by mistake (customer request)")
        MANAGER_ERROR = "manager_error", _("Manager mistake")

    class Status(models.TextChoices):
        REQUESTED = "requested", _("Requested")
        APPROVED = "approved", _("Approved — waiting for the part")
        REJECTED = "rejected", _("Rejected")
        REFUNDED = "refunded", _("Money refunded")

    order_item = models.ForeignKey(OrderItem, verbose_name=_("order item"), on_delete=models.CASCADE, related_name="returns")
    quantity = models.PositiveSmallIntegerField(_("quantity"), default=1)
    reason = models.CharField(_("reason"), max_length=16, choices=Reason.choices, default=Reason.DEFECT)
    description = models.TextField(_("customer description"), blank=True)
    photo = models.ImageField(
        _("photo"), storage=private_storage, upload_to=PrivateUploadPath("returns"), blank=True,
        validators=[validate_image_size],
    )
    status = models.CharField(_("status"), max_length=16, choices=Status.choices, default=Status.REQUESTED)
    base_amount = models.BigIntegerField(_("returned goods amount, so'm"), default=0)
    # Nuqson / menejer xatosida (sozlama yoqilgan bo'lsa) qaytarilayotgan qismga to'g'ri keladigan olib kelish narxi
    shipping_amount = models.BigIntegerField(_("shipping refunded, so'm"), default=0)
    commission_percent = models.PositiveSmallIntegerField(_("commission, %"), default=0)
    # Komissiya qaysi summadan olingani (sozlamaga qarab: buyurtma tovar summasi yoki qaytarilayotgan qism narxi)
    commission_base = models.BigIntegerField(_("commission is calculated from, so'm"), default=0)
    # Shu buyurtmaning oldingi qaytarishlarida ushlab qolingan komissiya (ikki marta ushlanmasligi uchun)
    commission_withheld_before = models.BigIntegerField(
        _("commission already withheld by earlier returns, so'm"), default=0
    )
    commission_amount = models.BigIntegerField(_("commission, so'm"), default=0)
    refund_amount = models.BigIntegerField(_("amount to refund, so'm"), default=0)
    manager_note = models.CharField(_("manager comment"), max_length=500, blank=True)
    created_at = models.DateTimeField(_("created"), auto_now_add=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=_("decided by"), on_delete=models.SET_NULL, null=True, blank=True)
    decided_at = models.DateTimeField(_("decided at"), null=True, blank=True)
    refunded_at = models.DateTimeField(_("refunded at"), null=True, blank=True)
    photos_purged_at = models.DateTimeField(_("photos deleted at"), null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("return")
        verbose_name_plural = _("returns")

    def __str__(self):
        return f"{self.order_item.order.number}: {self.order_item.name}"

    @property
    def commission_nominal(self) -> int:
        """Ushlab qolinishi kerak bo'lgan to'liq komissiya (asos × foiz), qaytarish summasiga cheklanmagan."""
        from apps.core.utils import percent_of

        return percent_of(self.commission_base, self.commission_percent)

    @property
    def reason_options(self):
        """Menejer sahifasi uchun: har bir sabab bo'yicha hisob-kitob (shu qaytarishning o'zi hisobga olinmaydi)."""
        from .services import calculate_return

        return [
            (value, label, calculate_return(self.order_item, self.quantity, value, ret=self))
            for value, label in self.Reason.choices
        ]


# --- Statik QR orqali to'lov ------------------------------------------------------------
# Egasi qarori (2026-12-16): onlayn to'lov integratsiyasi hozircha yo'q. Mijoz Click / Payme / Uzum yoki bank
# ilovasida statik QR ni skanerlaydi, summani o'zi kiritadi va to'laydi; so'ng chekni saytga yuklaydi.
# Menejer chekni tekshirib to'lovni tasdiqlaydi — shundan keyingina u `Payment` (CONFIRMED) bo'ladi.

# Click / Payme / Uzum va bank ilovalari statik QR ni PNG / JPG ko'rinishida beradi. SVG qabul qilinmaydi:
# u skript tashiy oladigan XML hujjat (ochiq /media/ orqali beriladi — saqlangan XSS xavfi).
QR_IMAGE_EXTENSIONS = ["png", "jpg", "jpeg", "webp"]
QR_IMAGE_FORMATS = {"PNG", "JPEG", "WEBP"}


def validate_qr_image(file):
    """QR rasmi: faqat PNG, JPG yoki WEBP — kengaytma va haqiqiy tarkib Pillow bilan tekshiriladi.
    Hajmi — UPLOAD_MAX_IMAGE_MB gacha."""
    import io
    from pathlib import PurePath

    from django.core.exceptions import ValidationError
    from PIL import Image

    validate_image_size(file)
    message = _("Upload the QR code as a PNG, JPG or WEBP image.")
    ext = PurePath(file.name or "").suffix.lower().lstrip(".")
    if ext not in QR_IMAGE_EXTENSIONS:
        raise ValidationError(message)
    position = file.tell() if hasattr(file, "tell") else 0
    try:
        file.seek(0)
        data = file.read()
    finally:
        file.seek(position)
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
            fmt = (image.format or "").upper()
    except Exception:  # noqa: BLE001 — har qanday o'qish xatosi = yaroqsiz rasm
        raise ValidationError(message) from None
    if fmt not in QR_IMAGE_FORMATS:
        raise ValidationError(message)


class PaymentQR(models.Model):
    """To'lov rekviziti: statik QR kod (Click, Payme, Uzum, bank ilovasi) va/yoki karta raqami. Ega yoki admin kiritadi.
    Rasm ixtiyoriy, lekin QR rasmi yoki karta raqamidan kamida bittasi bo'lishi shart (clean)."""

    class Provider(models.TextChoices):
        CLICK = "click", "Click"
        PAYME = "payme", "Payme"
        UZUM = "uzum", "Uzum"
        BANK = "bank", _("Bank app / card")
        OTHER = "other", _("Other")

    # Provayder → to'lov yozuvidagi usul (Payment.Method)
    PAYMENT_METHODS = {
        Provider.CLICK: "click",
        Provider.PAYME: "payme",
        Provider.UZUM: "uzum",
        Provider.BANK: "card",
        Provider.OTHER: "card",
    }

    title = models.CharField(_("title"), max_length=60, help_text=_("For example: Click, Payme, Uzum, Bank card."))
    provider = models.CharField(_("payment app"), max_length=16, choices=Provider.choices, default=Provider.CLICK)
    image = models.FileField(
        _("QR code image"), upload_to="payment_qr/", validators=[validate_qr_image], blank=True,
        help_text=_("PNG, JPG or WEBP. Not needed if you enter only a card number."),
    )
    recipient_name = models.CharField(_("recipient"), max_length=120, blank=True)
    card_number = models.CharField(
        _("card / account number (as shown)"), max_length=40, blank=True,
        help_text=_("Shown to customers as is. You can mask it, for example 8600 **** **** 1234."),
    )
    note = models.CharField(
        _("note for the customer"), max_length=255, blank=True,
        help_text=_("For example: “Shop name in the app: AUTOZAPCHAST”."),
    )
    sort_order = models.PositiveSmallIntegerField(_("order"), default=0)
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated"), auto_now=True)

    class Meta:
        ordering = ["sort_order", "id"]
        verbose_name = _("payment QR code")
        verbose_name_plural = _("payment QR codes")

    def __str__(self):
        return self.title

    def clean(self):
        from django.core.exceptions import ValidationError

        super().clean()
        if not self.image and not self.card_number.strip():
            raise ValidationError({"card_number": _("Enter a card number or upload a QR code image.")})

    @property
    def card_copy_text(self) -> str:
        """Nusxalash uchun karta raqami (bo'shliqsiz). Niqoblangan raqamni nusxalash foydasiz — bo'sh qaytadi."""
        text = re.sub(r"\s+", "", self.card_number)
        return text if text.isdigit() else ""

    @property
    def payment_method(self) -> str:
        return self.PAYMENT_METHODS.get(self.provider, Payment.Method.CARD_TRANSFER)


class PaymentClaim(models.Model):
    """Mijozning "To'ladim" xabari (chek bilan). Tasdiqlanmaguncha to'langan summaga qo'shilmaydi."""

    class Status(models.TextChoices):
        PENDING = "pending", _("Waiting for confirmation")
        CONFIRMED = "confirmed", _("Confirmed")
        REJECTED = "rejected", _("Rejected")

    order = models.ForeignKey(Order, verbose_name=_("order"), on_delete=models.CASCADE, related_name="payment_claims")
    amount = models.BigIntegerField(_("amount, so'm"))
    qr = models.ForeignKey(
        PaymentQR, verbose_name=_("QR code"), on_delete=models.SET_NULL, null=True, blank=True,
        related_name="claims",
    )
    method = models.CharField(
        _("payment app"), max_length=16, choices=Payment.Method.choices, default=Payment.Method.CARD_TRANSFER
    )
    receipt = models.ImageField(
        _("receipt"), storage=private_storage, upload_to=PrivateUploadPath("receipts"), blank=True,
        validators=[validate_image_size],
    )
    comment = models.CharField(_("customer comment"), max_length=300, blank=True)
    status = models.CharField(
        _("status"), max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True
    )
    reject_reason = models.CharField(_("rejection reason"), max_length=300, blank=True)
    payment = models.OneToOneField(
        Payment, verbose_name=_("payment"), on_delete=models.SET_NULL, null=True, blank=True,
        related_name="claim",
    )
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name=_("decided by"), on_delete=models.SET_NULL, null=True, blank=True)
    decided_at = models.DateTimeField(_("decided at"), null=True, blank=True)
    created_at = models.DateTimeField(_("created"), default=timezone.now, db_index=True)
    receipt_purged_at = models.DateTimeField(_("receipt deleted at"), null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = _("payment report")
        verbose_name_plural = _("payment reports")

    def __str__(self):
        return f"{self.order.number}: {self.amount} ({self.get_status_display()})"

    @property
    def app_label(self) -> str:
        """Mijoz tanlagan ilova nomi (QR nomi, QR o'chirilgan bo'lsa — usul nomi)."""
        return self.qr.title if self.qr_id and self.qr else str(self.get_method_display())
