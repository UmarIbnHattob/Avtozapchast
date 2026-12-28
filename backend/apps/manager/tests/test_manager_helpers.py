"""Menejer uchun yordamchilar: narx tarixi, yetkazib beruvchiga matn, tayyor savollar."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import translation

from apps.inquiries.models import Inquiry, InquiryItem, Quote, ReplyTemplate
from apps.inquiries.services import price_history
from apps.inquiries.supplier_text import _part_name, supplier_text
from apps.suppliers.models import Supplier
from conftest import add_quote

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _uzbek():
    with translation.override("uz"):  # oldingi testlardan qolgan til havolalarga ta'sir qilmasin
        yield


@pytest.fixture
def staff(client, manager_user):
    client.force_login(manager_user)
    return client


@pytest.fixture
def old_quote(customer, inquiry, usd_rate):
    """Boshqa so'rovda xuddi shu raqamga berilgan narx."""
    other = Inquiry.objects.create(customer=customer, make=inquiry.make, model=inquiry.model)
    item = InquiryItem.objects.create(inquiry=other, name="Amortizator", part_number="48510 60320")
    quote = add_quote(item, 600_000)
    quote.part_number, quote.brand_name, quote.cost, quote.currency = "4851060320", "KYB", 40, "USD"
    quote.supplier = Supplier.objects.create(name="Dubai Parts")
    quote.note = "eski izoh"
    quote.save()
    return quote


def _url(inquiry):
    return reverse("manager:inquiry", kwargs={"pk": inquiry.pk})


# --- Narx tarixi


def test_number_clean_is_kept_in_sync(old_quote):
    assert old_quote.number_clean == "4851060320"
    old_quote.part_number = "AB-12 3"
    old_quote.save(update_fields=["part_number"])
    old_quote.refresh_from_db()
    assert old_quote.number_clean == "AB123"


def test_history_by_number_and_not_from_the_same_request(inquiry, old_quote):
    item = inquiry.items.get(part_number="48510-60320")
    own = add_quote(item, 700_000)
    own.part_number = "48510-60320"
    own.save()
    assert price_history(item) == [old_quote]
    # Raqami yo'q qism: boshqa nomdagi narx chiqmaydi
    assert price_history(inquiry.items.get(name="Moy filtri")) == []


def test_history_by_name_needs_the_same_model(inquiry, customer):
    item = inquiry.items.get(name="Moy filtri")
    other = Inquiry.objects.create(customer=customer, make=inquiry.make, model=inquiry.model)
    quote = add_quote(InquiryItem.objects.create(inquiry=other, name="moy filtri"), 90_000)
    assert price_history(item) == ([quote] if inquiry.model_id else [])
    Inquiry.objects.filter(pk=other.pk).update(model=None)
    assert price_history(item) == []


def test_history_shown_and_reused_with_today_rate(staff, inquiry, old_quote):
    item = inquiry.items.get(part_number="48510-60320")
    page = staff.get(_url(inquiry)).content.decode()
    assert "Dubai Parts" in page and old_quote.item.inquiry.number in page and f"history={old_quote.pk}" in page
    response = staff.get(_url(inquiry), {"item": item.pk, "history": old_quote.pk})
    form = next(x for x in response.context["items"] if x.pk == item.pk).quote_form
    assert form.initial["brand_name"] == "KYB" and form.initial["cost"] == 40
    assert form.initial["supplier"] == old_quote.supplier_id
    # Eski sotuv narxi va mijozga izoh ko'chirilmaydi
    assert not form.initial.get("sale_price") and not form.initial.get("note")
    assert Quote.objects.count() == 1


@pytest.mark.parametrize("value", ["999999", "abc", ""])
def test_bad_history_id_is_ignored(staff, inquiry, value):
    item = inquiry.items.first()
    assert staff.get(_url(inquiry), {"item": item.pk, "history": value}).status_code == 200


def test_history_reacts_to_typed_number(staff, inquiry, old_quote):
    item = inquiry.items.get(name="Moy filtri")
    prefix = f"q{item.pk}"
    url = reverse("manager:price_preview", kwargs={"item_pk": item.pk})
    page = staff.post(url, {f"{prefix}-part_number": "48510-60320", "_prefix": prefix}).content.decode()
    assert "Dubai Parts" in page
    page = staff.post(url, {f"{prefix}-part_number": "485", "_prefix": prefix}).content.decode()
    assert "Dubai Parts" not in page


# --- Yetkazib beruvchiga matn


@pytest.fixture
def categories():
    call_command("seed_categories", stdout=StringIO())


def test_supplier_text_has_parts_but_no_personal_data(inquiry, categories):
    inquiry.customer.name = "Yashirin"
    inquiry.customer.save()
    inquiry.vin, inquiry.customer_comment = "JTMHV05J604123456", "maxfiy izoh"
    inquiry.save()
    phone = inquiry.customer.phone
    InquiryItem.objects.create(inquiry=inquiry, name=f"Old faralar {phone[4:6]} {phone[6:9]} {phone[9:]}", note="eslatma")
    for language in ("ru", "en"):
        text = supplier_text(inquiry, inquiry.items.all(), language)
        assert "JTMHV05J604123456" in text and "48510-60320" in text
        for hidden in ("Yashirin", "maxfiy izoh", "eslatma", phone, phone[9:]):
            assert hidden not in text
    english = supplier_text(inquiry, inquiry.items.all(), "en")
    assert "front" in english and "(Old amortizator)" in english and "2 pcs" in english
    russian = supplier_text(inquiry, inquiry.items.all(), "ru")
    assert "Амортизаторы, перед (Old amortizator)" in russian and "2 шт." in russian


@pytest.mark.parametrize("name,written_in,expected", [
    ("Orqa chap amortizator", "uz", "Shock absorbers, rear, left (Orqa chap amortizator)"),
    ("Генератор", "ru", "Alternators (Генератор)"),
    ("Qandaydir qism", "uz", "Qandaydir qism"),  # umumiy "qism" so'zi taxminga asos emas
    ("Ehtiyot qism", "uz", "Ehtiyot qism"),
])
def test_part_name_translation(categories, name, written_in, expected):
    with translation.override("en"):
        assert _part_name(name, "en", written_in) == expected


def test_english_old_is_not_front(categories):
    with translation.override("ru"):
        assert _part_name("old alternator", "ru", "en") == "Генераторы (old alternator)"


def test_supplier_text_keeps_names_written_in_that_language(inquiry):
    inquiry.language = "ru"
    item = inquiry.items.first()
    item.name = "Амортизатор передний"
    text = supplier_text(inquiry, [item], "ru")
    assert "1. Амортизатор передний" in text and "(" not in text


def test_supplier_sheet_only_while_request_is_open(staff, inquiry):
    assert 'id="sheet-supplier"' in staff.get(_url(inquiry)).content.decode()
    Inquiry.objects.filter(pk=inquiry.pk).update(status=Inquiry.Status.ACCEPTED)
    assert 'data-sheet-open="sheet-supplier"' not in staff.get(_url(inquiry)).content.decode()


# --- Tayyor savollar


def test_ready_questions_are_in_customer_language(staff, inquiry):
    inquiry.customer.language = "ru"
    inquiry.customer.save()
    template = ReplyTemplate.objects.first()
    hidden = ReplyTemplate.objects.create(title="Yashirin savol", text="x", is_active=False)
    page = staff.get(_url(inquiry)).content.decode()
    assert template.text_ru in page and template.title_uz in page.replace("&#x27;", "'")
    assert hidden.title not in page


def test_seeded_questions_have_all_languages():
    assert ReplyTemplate.objects.count() == 7
    for template in ReplyTemplate.objects.all():
        for code in ("uz", "uz_cyrl", "ru", "en"):
            assert getattr(template, f"title_{code}") and getattr(template, f"text_{code}")


def test_text_falls_back_to_uzbek():
    template = ReplyTemplate.objects.create(title="T", text_uz="Salom")
    assert template.text_for("en") == "Salom" and template.text_for("uz-cyrl") == "Salom"


def test_manager_can_edit_ready_questions(staff):
    assert staff.get(reverse("admin:inquiries_replytemplate_add")).status_code == 200
    assert staff.get(reverse("admin:inquiries_replytemplate_changelist")).status_code == 200
    assert reverse("admin:inquiries_replytemplate_changelist") in staff.get(reverse("manager:more")).content.decode()
