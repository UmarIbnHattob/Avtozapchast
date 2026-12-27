"""QA 2-tur tuzatishlari (buyurtmalar): qaytarish komissiyasi taqsimoti, olib kelish ulushi qoldig'i,
viloyatga yetkazish narxi va qotirilgan oldindan to'lov, kutilayotgan "To'ladim" xabari bilan yopish,
QR rasmi (SVG yo'q), lokal media sarlavhalari, shaxsiy fayllar vaqtinchalik papkada, mijoz summasi maydoni."""

import itertools
from importlib import import_module

import pytest
from django.apps import apps as django_apps
from django.conf import settings as django_settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import RequestFactory

from apps.core.models import BusinessSettings
from apps.inquiries.models import Quote
from apps.orders import payments
from apps.orders import services
from apps.orders.forms import PaymentClaimForm
from apps.orders.models import Order, OrderItem, Payment, PaymentClaim, PaymentQR, ReturnRequest
from conftest import make_png

pytestmark = pytest.mark.django_db

CE = ReturnRequest.Reason.CUSTOMER_ERROR
DEFECT = ReturnRequest.Reason.DEFECT


def _settings(**values):
    biz = BusinessSettings.get()
    for key, value in values.items():
        setattr(biz, key, value)
    biz.save()
    return biz


def _new_order(quoted_inquiry):
    quotes = list(Quote.objects.filter(item__inquiry=quoted_inquiry).order_by("id"))
    return services.confirm_order(services.create_order_from_quotes(quoted_inquiry, [quotes[0], quotes[2]]))


def _completed_with_lines(quoted_inquiry, user, lines):
    """Yakunlangan buyurtma, qatorlari: [(narx, soni, olib kelish narxi)]."""
    order = _new_order(quoted_inquiry)
    order.items.all().delete()
    for i, (price, quantity, shipping) in enumerate(lines):
        OrderItem.objects.create(order=order, name=f"Qism {i}", price=price, quantity=quantity, shipping_price=shipping)
    services.recalculate_totals(order, recompute_advance=True)
    services.record_payment(order, Payment.Kind.ADVANCE, order.total, Payment.Method.CASH)
    services.confirm_advance(order, user)
    for status in (Order.Status.ORDERED_ABROAD, Order.Status.ARRIVED, Order.Status.SHIPPED_TO_REGION,
                   Order.Status.COMPLETED):
        order = services.change_status(order, status, user)
    return order


def _item(order, price):
    return order.items.get(price=price)


def _fresh(ret):
    return ReturnRequest.objects.get(pk=ret.pk)


# --- 1. Qaytarish komissiyasi: qaror tartibidan qat'i nazar bir marta ----------------------------------


@pytest.fixture
def ten_million_order(quoted_inquiry, manager_user):
    """Tovar summasi 10 000 000 (1 000 000 + 5 000 000 + 4 000 000), nominal komissiya 2 000 000."""
    order = _completed_with_lines(quoted_inquiry, manager_user, [(1_000_000, 1, 0), (5_000_000, 1, 0),
                                                                   (4_000_000, 1, 0)])
    assert order.goods_total == 10_000_000
    return order


def test_commission_under_withholding_fixed(ten_million_order, manager_user):
    """QA: R2 avval tasdiqlanadi, keyin R1 rad etiladi — R2 to'liq 2 000 000 ushlaydi (avval 1 000 000 qolardi)."""
    order = ten_million_order
    r1 = services.create_return_request(_item(order, 1_000_000), 1, CE)
    r2 = services.create_return_request(_item(order, 5_000_000), 1, CE)
    assert (r1.commission_amount, r2.commission_amount) == (1_000_000, 1_000_000)
    services.decide_return(r2, True, user=manager_user)
    services.decide_return(r1, False, user=manager_user)
    r2 = _fresh(r2)
    assert r2.status == ReturnRequest.Status.APPROVED
    assert (r2.commission_withheld_before, r2.commission_amount, r2.refund_amount) == (0, 2_000_000, 3_000_000)


def test_commission_over_withholding_fixed(ten_million_order, manager_user):
    """QA: R1 "nuqson", R2 mijoz xatosi (2 000 000) tasdiqlanadi; keyin R1 sababi mijoz xatosiga o'zgartirilib
    tasdiqlanadi — jami 2 000 000 (avval 3 000 000 bo'lardi)."""
    order = ten_million_order
    r1 = services.create_return_request(_item(order, 1_000_000), 1, DEFECT)
    r2 = services.create_return_request(_item(order, 5_000_000), 1, CE)
    assert r2.commission_amount == 2_000_000
    services.decide_return(r2, True, user=manager_user)
    r1 = services.decide_return(r1, True, reason=CE, user=manager_user)
    r2 = _fresh(r2)
    assert (r1.commission_amount, r1.refund_amount) == (1_000_000, 0)
    assert (r2.commission_withheld_before, r2.commission_amount, r2.refund_amount) == (1_000_000, 1_000_000, 4_000_000)
    assert r1.commission_amount + r2.commission_amount == 2_000_000


def test_refunded_return_is_immutable(ten_million_order, manager_user):
    """Pul qaytarilgan qaytarish o'zgarmaydi — farq faqat hali qaytarilmaganlarida to'g'rilanadi."""
    order = ten_million_order
    r1 = services.create_return_request(_item(order, 1_000_000), 1, DEFECT)
    r2 = services.create_return_request(_item(order, 5_000_000), 1, CE)
    services.decide_return(r2, True, user=manager_user)
    services.mark_return_refunded(_fresh(r2), Payment.Method.CASH, manager_user)
    r1 = services.decide_return(r1, True, reason=CE, user=manager_user)
    r2 = _fresh(r2)
    assert (r2.commission_amount, r2.refund_amount) == (2_000_000, 3_000_000)  # o'zgarmadi
    assert (r1.commission_withheld_before, r1.commission_amount, r1.refund_amount) == (2_000_000, 0, 1_000_000)


# Har bir qaytarish: (qism narxi, so'ralgan sabab, qaror: (tasdiqlash?, yangi sabab yoki None))
SCENARIOS = [
    [(1_000_000, CE, (True, None)), (5_000_000, CE, (False, None)), (4_000_000, CE, (True, None))],
    [(1_000_000, DEFECT, (True, CE)), (5_000_000, CE, (True, None)), (4_000_000, CE, (True, DEFECT))],
    [(1_000_000, CE, (False, None)), (5_000_000, DEFECT, (True, CE)), (4_000_000, CE, (True, None))],
    [(1_000_000, CE, (True, None)), (5_000_000, CE, (True, None)), (4_000_000, CE, (True, None))],
]


def _check_invariants(order, refunded_snapshot):
    nominal = 2_000_000
    live = list(
        ReturnRequest.objects.filter(order_item__order=order).exclude(status=ReturnRequest.Status.REJECTED)
        .order_by("created_at", "pk")
    )
    ce = [r for r in live if r.reason == CE]
    total_commission = sum(r.commission_amount for r in live)
    assert total_commission <= nominal
    if not refunded_snapshot:
        # Pul hali qaytarilmagan: jami aynan min(nominal, mijoz xatosidagi qaytarishlar summasi)
        assert total_commission == min(nominal, sum(r.base_amount + r.shipping_amount for r in ce))
    refunded = [r for r in live if r.status == ReturnRequest.Status.REFUNDED]
    open_returns = [r for r in live if r.status != ReturnRequest.Status.REFUNDED]
    withheld = sum(r.commission_amount for r in refunded)
    for r in open_returns:  # taqsimot: avval pul qaytarilganlar, keyin qolganlari yaratilgan tartibda
        amount = r.base_amount + r.shipping_amount
        percent_nominal = nominal if r.reason == CE else 0
        assert r.commission_withheld_before == withheld
        assert r.commission_amount == min(amount, max(0, percent_nominal - withheld))
        withheld += r.commission_amount
    for r in live:
        assert 0 <= r.commission_amount <= r.base_amount + r.shipping_amount
        assert r.refund_amount == r.base_amount + r.shipping_amount - r.commission_amount
    for pk, values in refunded_snapshot.items():
        r = ReturnRequest.objects.get(pk=pk)
        assert (r.commission_amount, r.refund_amount) == values


@pytest.mark.parametrize("scenario", range(len(SCENARIOS)))
@pytest.mark.parametrize("order_of_decisions", list(itertools.permutations(range(3))))
@pytest.mark.parametrize("refund_as_we_go", [False, True])
def test_commission_total_never_exceeds_nominal_in_any_decision_order(
    quoted_inquiry, manager_user, scenario, order_of_decisions, refund_as_we_go,
):
    order = _completed_with_lines(quoted_inquiry, manager_user, [(1_000_000, 1, 0), (5_000_000, 1, 0),
                                                                   (4_000_000, 1, 0)])
    plan = SCENARIOS[scenario]
    returns = [services.create_return_request(_item(order, price), 1, reason) for price, reason, _d in plan]
    refunded = {}
    _check_invariants(order, refunded)
    for index in order_of_decisions:
        approve, new_reason = plan[index][2]
        ret = services.decide_return(_fresh(returns[index]), approve, reason=new_reason, user=manager_user)
        if approve and refund_as_we_go:
            ret = services.mark_return_refunded(ret, Payment.Method.CASH, manager_user)
            refunded[ret.pk] = (ret.commission_amount, ret.refund_amount)
        _check_invariants(order, refunded)
    # To'langan pul = qaytarilgan summalar yig'indisi (oxirida hammasi qaytariladi)
    for ret in ReturnRequest.objects.filter(order_item__order=order, status=ReturnRequest.Status.APPROVED):
        services.mark_return_refunded(ret, Payment.Method.CASH, manager_user)
    order.refresh_from_db()
    refunded_total = sum(
        ReturnRequest.objects.filter(order_item__order=order, status=ReturnRequest.Status.REFUNDED)
        .values_list("refund_amount", flat=True)
    )
    assert order.amount_refunded == refunded_total


# --- 9. Olib kelish ulushi: qismlab qaytarishda so'm yo'qolmaydi ----------------------------------------


def test_partial_defect_returns_refund_full_line_shipping(quoted_inquiry, manager_user):
    """QA: 3 dona, olib kelish 100 000, uchta "nuqson" qaytarish (1 tadan) → 33 333 + 33 333 + 33 334."""
    order = _completed_with_lines(quoted_inquiry, manager_user, [(1_000_000, 3, 100_000)])
    item = order.items.get()
    shares = []
    for _i in range(3):
        ret = services.create_return_request(item, 1, DEFECT, by_manager=True)
        shares.append(ret.shipping_amount)
    assert shares == [33_333, 33_333, 33_334]
    assert sum(shares) == 100_000


def test_partial_returns_shipping_with_rejection_and_customer_error(quoted_inquiry, manager_user):
    order = _completed_with_lines(quoted_inquiry, manager_user, [(1_000_000, 4, 333_333)])
    item = order.items.get()
    r1 = services.create_return_request(item, 3, DEFECT, by_manager=True)
    assert r1.shipping_amount == 249_999  # 333 333 × 3 // 4
    r2 = services.create_return_request(item, 1, DEFECT, by_manager=True)
    assert r2.shipping_amount == 83_334  # qoldiq
    assert r1.shipping_amount + r2.shipping_amount == 333_333
    # Birinchisi rad etilsa — ikkinchisi endi birinchi bo'lak (1/4) ulushini oladi
    services.decide_return(r1, False, user=manager_user)
    assert _fresh(r2).shipping_amount == 83_333
    # Mijoz xatosidagi donalarga olib kelish qaytarilmaydi, nuqsonlilarga — yig'ma ulush
    r3 = services.create_return_request(item, 2, CE, by_manager=True)
    r4 = services.create_return_request(item, 1, DEFECT, by_manager=True)
    assert r3.shipping_amount == 0
    # 1-dona (r2) va 4-dona (r4) ulushlari; 2–3-donalar (mijoz xatosi) ulushi qaytarilmaydi
    assert (_fresh(r2).shipping_amount, r4.shipping_amount) == (333_333 // 4, 333_333 - 333_333 * 3 // 4)


# --- 2 / 3. Viloyatga yetkazish narxi va qotirilgan oldindan to'lov --------------------------------------


def test_delivery_fee_after_advance_confirmed_updates_total_only(quoted_inquiry, manager_user):
    order = _new_order(quoted_inquiry)
    services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH)
    services.confirm_advance(order, manager_user)
    before = (order.advance_percent, order.advance_amount)
    order, changed = services.set_delivery_fee(order, 150_000)
    order.refresh_from_db()
    assert not changed
    assert order.delivery_fee == 150_000
    assert order.total == order.goods_total + order.shipping_total + 150_000
    assert (order.advance_percent, order.advance_amount) == before
    assert order.balance_due == order.total - order.amount_paid


def test_advance_frozen_when_settings_change(quoted_inquiry):
    """QA: sozlamada past foiz 40% qilinsa — mavjud buyurtmaning oldindan to'lovi o'zgarmaydi."""
    order = _new_order(quoted_inquiry)
    assert (order.advance_percent, order.advance_amount) == (30, 3_060_000)
    assert order.advance_rules["percent_low"] == 30
    _settings(advance_percent_low=40, advance_includes_shipping=True)
    order, changed = services.set_delivery_fee(order, 150_000)
    order.refresh_from_db()
    assert not changed and (order.advance_percent, order.advance_amount) == (30, 3_060_000)
    # Hatto aniq qayta hisoblash so'ralsa ham — buyurtmadagi qoidalar surati bo'yicha (joriy sozlama emas)
    services.recalculate_totals(order, recompute_advance=True)
    order.refresh_from_db()
    assert (order.advance_percent, order.advance_amount) == (30, 3_060_000)


def test_advance_recomputed_only_with_snapshot_rule_before_any_payment(quoted_inquiry, manager_user):
    """Buyurtma qoidalarida "chegarada yetkazish ham" yoqilgan bo'lsa va hali to'lov yo'q bo'lsa — yetkazish
    narxi chegaradan oshirsa, yuqori foiz (buyurtma suratidagi) qo'llanadi; to'lovdan keyin — o'zgarmaydi."""
    _settings(threshold_includes_delivery=True, advance_threshold=10_300_000)
    order = _new_order(quoted_inquiry)  # tovar 10 200 000
    assert order.advance_percent == 30
    _settings(advance_percent_high=70, threshold_includes_delivery=False)  # keyingi o'zgarish ta'sir qilmaydi
    order, changed = services.set_delivery_fee(order, 200_000)
    assert changed and order.advance_percent == 50 and order.advance_amount == 5_100_000
    order, changed = services.set_delivery_fee(order, 0)
    assert changed and order.advance_percent == 30
    # To'lov kelgandan keyin — oldindan to'lov qotadi
    services.record_payment(order, Payment.Kind.ADVANCE, 1_000, Payment.Method.CASH)
    order, changed = services.set_delivery_fee(order, 500_000)
    order.refresh_from_db()
    assert not changed and order.advance_percent == 30 and order.delivery_fee == 500_000


def test_advance_not_recomputed_while_payment_claim_pending(quoted_inquiry):
    _settings(threshold_includes_delivery=True, advance_threshold=10_300_000)
    order = _new_order(quoted_inquiry)
    payments.create_payment_claim(order, 1_000_000, receipt=make_png())
    order, changed = services.set_delivery_fee(order, 200_000)
    assert not changed and order.advance_percent == 30


def test_delivery_fee_rejected_on_closed_order_or_below_paid(quoted_inquiry, manager_user):
    order = _new_order(quoted_inquiry)
    services.record_payment(order, Payment.Kind.ADVANCE, order.total, Payment.Method.CASH)
    order, _changed = services.set_delivery_fee(order, 100_000)
    # To'langan summadan kam jami bo'lmaydi (to'langan = tovar + olib kelish; yetkazishni 0 ga tushirib bo'lmaydi)
    services.record_payment(order, Payment.Kind.REMAINING, 100_000, Payment.Method.CASH)
    with pytest.raises(ValidationError):
        services.set_delivery_fee(order, 50_000)
    services.cancel_order(order, "voz kechdi", 0, manager_user)
    with pytest.raises(ValidationError):
        services.set_delivery_fee(order, 200_000)


def test_order_creation_stores_advance_rules_snapshot(quoted_inquiry):
    _settings(advance_percent_low=35)
    order = _new_order(quoted_inquiry)
    assert order.advance_rules == {
        "threshold": 50_000_000, "percent_low": 35, "percent_high": 50,
        "threshold_includes_delivery": False, "advance_includes_shipping": False,
    }
    assert order.advance_percent == 35


# --- 4. Kutilayotgan "To'ladim" xabari bilan bekor qilish / yakunlash yo'q -------------------------------


def test_cancel_blocked_while_payment_claim_pending(quoted_inquiry, manager_user):
    order = _new_order(quoted_inquiry)
    claim = payments.create_payment_claim(order, order.advance_amount, receipt=make_png())
    calc = services.calculate_cancellation(order, 0)
    assert calc.pending_claims == 1
    with pytest.raises(ValidationError) as exc:
        services.cancel_order(order, "voz kechdi", 0, manager_user)
    assert exc.value.code == "pending_claims"
    order.refresh_from_db()
    assert order.status == Order.Status.AWAITING_ADVANCE
    # Xabar tasdiqlangach — bekor qilish to'langan pul bilan hisoblanadi
    payments.confirm_payment_claim(claim, manager_user)
    cancellation = services.cancel_order(order, "voz kechdi", 0, manager_user)
    assert cancellation.advance_paid == order.advance_amount


def test_complete_blocked_while_payment_claim_pending(quoted_inquiry, manager_user):
    order = _new_order(quoted_inquiry)
    services.record_payment(order, Payment.Kind.ADVANCE, order.advance_amount, Payment.Method.CASH)
    services.confirm_advance(order, manager_user)
    for status in (Order.Status.ORDERED_ABROAD, Order.Status.ARRIVED, Order.Status.READY_FOR_PICKUP):
        order = services.change_status(order, status, manager_user)
    claim = payments.create_payment_claim(order, 100_000, receipt=make_png())
    services.record_payment(order, Payment.Kind.REMAINING, order.balance_due, Payment.Method.CASH)
    with pytest.raises(ValidationError) as exc:
        services.change_status(order, Order.Status.COMPLETED, manager_user)
    assert exc.value.code == "pending_claims"
    payments.reject_payment_claim(claim, "pul tushmagan", manager_user)
    order = services.change_status(order, Order.Status.COMPLETED, manager_user)
    assert order.status == Order.Status.COMPLETED


# --- 5. QR: SVG yo'q; lokal media xavfsiz sarlavhalar bilan -------------------------------------------


def test_migration_disables_existing_svg_qr_codes():
    name = default_storage.save("payment_qr/old.svg", ContentFile(b"<svg/>"))
    svg = PaymentQR.objects.create(title="Old", image=make_png("tmp.png"))
    PaymentQR.objects.filter(pk=svg.pk).update(image=name)
    png = PaymentQR.objects.create(title="Click", image=make_png("click.png"))
    migration = import_module("apps.orders.migrations.0006_advance_rules_qr_no_svg")
    migration.disable_svg_qr_codes(django_apps, None)
    svg.refresh_from_db()
    png.refresh_from_db()
    assert not svg.is_active and png.is_active
    assert not default_storage.exists(name)


def test_debug_media_view_sends_sandbox_csp_and_nosniff(settings, tmp_path):
    from config.urls import serve_media

    root = tmp_path / "media"
    (root / "payment_qr").mkdir(parents=True)
    (root / "payment_qr" / "x.svg").write_bytes(b'<svg xmlns="http://www.w3.org/2000/svg"><script>1</script></svg>')
    response = serve_media(RequestFactory().get("/media/payment_qr/x.svg"), "payment_qr/x.svg", document_root=root)
    assert "sandbox" in response["Content-Security-Policy"]
    assert "default-src 'none'" in response["Content-Security-Policy"]
    assert response["X-Content-Type-Options"] == "nosniff"


# --- 11. Shaxsiy fayllar testda vaqtinchalik papkaga yoziladi -----------------------------------------


def test_private_files_go_to_temporary_storage(quoted_inquiry, tmp_path):
    order = _new_order(quoted_inquiry)
    claim = payments.create_payment_claim(order, 1_000, receipt=make_png("chek.png"))
    location = str(django_settings.STORAGES["private"]["OPTIONS"]["location"])
    assert location.startswith(str(tmp_path))
    assert claim.receipt.path.startswith(location)
    assert not claim.receipt.path.startswith(str(django_settings.PRIVATE_MEDIA_ROOT))
    assert PaymentClaim._meta.get_field("receipt").storage.location == location
    assert ReturnRequest._meta.get_field("photo").storage.location == location


# --- 12. Mijozning summa maydoni ----------------------------------------------------------------------


def _amount_form(value):
    form = PaymentClaimForm(data={"amount": value, "app": "other"}, files={"receipt": make_png()}, qrs=[],
                            receipt_required=True)
    form.is_valid()
    return form


@pytest.mark.parametrize("value, expected", [
    ("1500000", 1_500_000),
    ("1 500 000", 1_500_000),
    ("1\u00a0500\u00a0000", 1_500_000),
    ("1\u2009500\u2009000", 1_500_000),
    ("1\u202f500\u202f000", 1_500_000),
    (" 1 500 000 so'm ", 1_500_000),
    ("250000 сум", 250_000),
])
def test_claim_amount_accepts_whole_som(value, expected):
    form = _amount_form(value)
    assert "amount" not in form.errors
    assert form.cleaned_data["amount"] == expected


@pytest.mark.parametrize("value", ["-5", "−5", "1.5", "12,5", "1.500.000", "1,500,000", "1500000.00", "abc",
                                   "15 mln", "0", "000", "1e6", "", "12345678901234"])
def test_claim_amount_rejects_odd_input(value):
    form = _amount_form(value)
    assert "amount" in form.errors
