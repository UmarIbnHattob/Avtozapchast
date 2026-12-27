"""To'lov rekviziti o'zgarsa — egaga Telegram xabari (qaysi yo'l bilan o'zgartirilsa ham)."""

import pytest
from django.urls import reverse

from apps.core.models import BusinessSettings
from apps.manager.tests.test_staff import _settings_data
from apps.notifications import payment_watch
from apps.orders.models import PaymentQR

pytestmark = pytest.mark.django_db

OLD, NEW = "8600 0000 0000 0001", "9860 0000 0000 0002"


@pytest.fixture
def owner(django_user_model):
    # Oddiy bildirishnomalar o'chirilgan bo'lsa ham bu xabar boradi
    return django_user_model.objects.create_user(
        username="ega", password="Parol-12345", role="owner", telegram_id=999, receives_notifications=False
    )


@pytest.fixture
def sent(monkeypatch):
    calls = []
    monkeypatch.setattr(payment_watch, "_enqueue_telegram", lambda chat, text, buttons=None: calls.append((chat, text, buttons)))
    return calls


@pytest.fixture
def card(db):
    return PaymentQR.objects.create(title="Bank kartasi", provider="bank", card_number=OLD, recipient_name="EGA")


@pytest.fixture
def post(client, manager_user, django_capture_on_commit_callbacks):
    client.force_login(manager_user)

    def do(url, data, status=302):
        with django_capture_on_commit_callbacks(execute=True):
            response = client.post(url, data)
        assert response.status_code == status
        return response

    return do


def _data(**extra):
    return {"provider": "bank", "title_uz": "Bank kartasi", "card_number": OLD, "recipient_name": "EGA",
            "sort_order": "0", "is_active": "on"} | extra


def test_manager_changes_card_number(owner, card, post, sent):
    post(reverse("manager:payment_qr_edit", args=[card.pk]), _data(card_number=NEW, recipient_name="<b>X</b>"))
    (chat, text, buttons), = sent  # faqat egaga, bitta xabar
    assert chat == 999
    assert OLD in text and NEW in text and "menejer" in text
    assert "&lt;b&gt;X" in text and "<b><b>X" not in text
    assert buttons[0][0]["url"].endswith(reverse("manager:payment_qrs"))


def test_add_hide_and_delete_card(owner, post, sent):
    post(reverse("manager:payment_qrs"), _data(card_number=NEW))
    card = PaymentQR.objects.get()
    assert NEW in sent[-1][1] and "qo‘shildi" in sent[-1][1]
    post(reverse("manager:payment_qr_edit", args=[card.pk]), {k: v for k, v in _data(card_number=NEW).items() if k != "is_active"})
    assert "ha → <b>yo‘q</b>" in sent[-1][1]
    post(reverse("manager:payment_qr_delete", args=[card.pk]), {})
    assert NEW in sent[-1][1] and "o‘chirildi" in sent[-1][1]
    assert len(sent) == 3


def test_no_message_without_real_change(owner, card, post, sent):
    url = reverse("manager:payment_qr_edit", args=[card.pk])
    post(url, _data(title_uz_cyrl=card.title_uz_cyrl or "", sort_order="5"))
    post(url, _data(card_number=""), status=400)  # xato: saqlanmadi
    assert sent == []


def test_change_through_admin_form_is_reported(owner, card, post, sent):
    post(reverse("admin:orders_paymentqr_change", args=[card.pk]), _data(card_number=NEW))
    assert len(sent) == 1 and NEW in sent[0][1]
    post(reverse("admin:orders_paymentqr_delete", args=[card.pk]), {"post": "yes"})
    assert len(sent) == 2


def test_payment_instructions_are_watched(owner, post, sent):
    url = reverse("manager:settings")
    data = _settings_data()
    post(url, data)
    sent.clear()
    post(url, data | {"advance_percent_low": "35"})
    assert sent == []  # boshqa sozlama saqlansa — xabar yo'q
    post(url, data | {"payment_instructions_ru": f"Karta {NEW}"})
    assert len(sent) == 1 and NEW in sent[0][1]
    assert BusinessSettings.get().payment_instructions_ru == f"Karta {NEW}"


def test_owner_without_telegram_id(owner, card, client, post, sent):
    owner.telegram_id = None
    owner.save()
    post(reverse("manager:payment_qr_edit", args=[card.pk]), _data(card_number=NEW))  # xatosiz saqlanadi
    assert sent == []
    client.force_login(owner)
    assert "Telegram ID’ingiz" in client.get(reverse("manager:payment_qrs")).content.decode()
