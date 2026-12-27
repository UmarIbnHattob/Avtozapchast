"""To'lov rekvizitlari (karta, QR, to'lov ko'rsatmalari) o'zgarsa — saytning egasiga Telegram xabari.

Menejer va administratorlar ham rekvizitni o'zgartira oladi, mijozlar esa pulni shu yerga o'tkazadi. Shuning uchun xabar
egaga har doim boradi (`receives_notifications` o'chiq bo'lsa ham) va o'zgarishning eski va yangi qiymatini ko'rsatadi.
Rekvizitni saqlaydigan har bir joy `watch_payment_details(user)` ichida ishlaydi.
"""

import logging
from contextlib import contextmanager

from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from apps.core.models import BusinessSettings

from .services import _defer, _enqueue_telegram, _esc, _open_button, _short

logger = logging.getLogger(__name__)

LANGS = {"uz": "O‘zbekcha", "uz_cyrl": "Ўзбекча", "ru": "Русский", "en": "English"}
VALUE_LIMIT = 300

# Mijoz ko'radigan maydonlar (tartib raqami kuzatilmaydi)
QR_FIELDS = (
    "provider", "card_number", "recipient_name", "image", "is_active",
    *(f"title_{code}" for code in LANGS), *(f"note_{code}" for code in LANGS),
)
SETTINGS_FIELDS = tuple(f"payment_instructions_{code}" for code in LANGS)


def _snapshot() -> tuple[dict, dict]:
    from apps.orders.models import PaymentQR

    cards = {row["pk"]: row for row in PaymentQR.objects.order_by("pk").values("pk", *QR_FIELDS)}
    texts = BusinessSettings.objects.filter(pk=1).values(*SETTINGS_FIELDS).first() or {}
    return cards, texts


@contextmanager
def watch_payment_details(user):
    """Blok ichida rekvizit o'zgarsa, tranzaksiyadan keyin egaga xabar yuboriladi."""
    before = _snapshot()
    yield
    after = _snapshot()
    if before != after:
        _defer(_send_changed, getattr(user, "pk", None), before, after)


def _value(name, value) -> str:
    from apps.orders.models import PaymentQR

    if name == "provider":
        value = dict(PaymentQR.Provider.choices).get(value, value)
    elif name == "is_active":
        value = _("yes") if value else _("no")
    return _esc(_short(str(value or ""), VALUE_LIMIT)) or "—"


def _label(name) -> str:
    labels = {
        "provider": _("Payment app"), "card_number": _("Card number"), "recipient_name": _("Recipient"),
        "is_active": _("Shown to customers"),
    }
    if name in labels:
        return labels[name]
    prefix, code = next((name[: -len(code) - 1], code) for code in LANGS if name.endswith(f"_{code}"))
    base = {"title": _("Title"), "note": _("Note"), "payment_instructions": _("Payment instructions")}[prefix]
    return f"{base} ({LANGS[code]})"


def _changes(old: dict, new: dict, names) -> list[str]:
    lines = []
    for name in names:
        a, b = old.get(name), new.get(name)
        if (a or "") == (b or ""):
            continue
        if name == "image":
            if not b:
                lines.append(_("QR code image removed"))
            else:
                lines.append(_("QR code image replaced") if a else _("QR code image added"))
        else:
            lines.append(f"{_label(name)}: {_value(name, a)} → <b>{_value(name, b)}</b>")
    return lines


def _card_lines(row: dict) -> list[str]:
    return [f"{_label(name)}: {_value(name, row[name])}" for name in ("card_number", "recipient_name", "is_active")]


def _send_changed(user_id, before, after):
    User = get_user_model()
    owner = User.objects.filter(role=User.Role.OWNER, is_active=True).first()
    if owner is None or not owner.telegram_id:
        logger.warning("To'lov rekviziti o'zgardi, lekin egasining Telegram ID'si kiritilmagan — xabar yuborilmadi")
        return
    user = User.objects.filter(pk=user_id).first()
    (old_cards, old_texts), (new_cards, new_texts) = before, after
    with translation.override(settings.LANGUAGE_CODE):
        heading, added, deleted = _("⚠️ Payment details changed"), _("added"), _("deleted")
        lines = [f"<b>{heading}</b>"]
        if user is not None:
            who = f"{user} ({user.get_role_display()}, {user.username})"
            lines.append(_("Changed by: %(user)s") % {"user": _esc(who)})
        lines.append(_("Time: %(time)s") % {"time": timezone.localtime().strftime("%d.%m.%Y %H:%M")})
        for pk in sorted(old_cards.keys() | new_cards.keys()):
            old, new = old_cards.get(pk), new_cards.get(pk)
            if old == new:
                continue
            title = _esc((new or old)["title_uz"])
            if old is None:
                lines += ["", f"<b>{title}</b> — {added}", *_card_lines(new)]
            elif new is None:
                lines += ["", f"<b>{title}</b> — {deleted}", *_card_lines(old)]
            else:
                lines += ["", f"<b>{title}</b>", *_changes(old, new, QR_FIELDS)]
        texts = _changes(old_texts, new_texts, SETTINGS_FIELDS)
        if texts:
            lines += ["", *texts]
        lines += ["", _("If you do not recognise this change, check the card right away and block the employee "
                        "in the “Staff” section.")]
        buttons = _open_button(_("Open in panel"), reverse("manager:payment_qrs"))
        _enqueue_telegram(owner.telegram_id, "\n".join(lines), buttons)
