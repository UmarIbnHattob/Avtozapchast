"""apps/core/django_messages.py dagi matnlar Django'ning o'z msgid'lari bilan harfma-harf bir xil (aks holda uz_Cyrl
tarjimasi ishlamaydi)."""

import re
from pathlib import Path

import django

from apps.core import admin_messages, django_messages


def _django_msgids():
    po = Path(django.__file__).parent / "conf" / "locale" / "ru" / "LC_MESSAGES" / "django.po"
    text = po.read_text(encoding="utf-8")
    ids = set()
    for block in re.findall(r'^msgid((?:\s*"[^\n]*"\n)+)', text, flags=re.M):
        ids.add("".join(re.findall(r'"(.*)"', block)).replace('\\"', '"'))
    for block in re.findall(r'^msgid_plural((?:\s*"[^\n]*"\n)+)', text, flags=re.M):
        ids.add("".join(re.findall(r'"(.*)"', block)).replace('\\"', '"'))
    return ids


def test_messages_match_django_catalog():
    known = _django_msgids()
    for msgid in django_messages.MESSAGES:
        assert msgid in known, msgid
    # ngettext_lazy proksisi argumentlarini saqlamaydi — manba matnidan o'qiladi (makemessages ham shunday o'qiydi)
    source = Path(django_messages.__file__).read_text(encoding="utf-8")
    pairs = re.findall(r'ngettext_lazy\(\s*"([^"]+)",\s*"([^"]+)"', source)
    assert len(pairs) == len(django_messages.PLURAL_MESSAGES)
    for singular, plural in pairs:
        assert singular in known, singular
        assert plural in known, plural


def _contrib_msgids(app):
    po = Path(django.__file__).parent / "contrib" / app / "locale" / "en" / "LC_MESSAGES" / "django.po"
    text = po.read_text(encoding="utf-8")
    blocks = re.findall(r'^msgid(?:_plural)?((?:\s*"[^\n]*"\n)+)', text, flags=re.M)
    return {"".join(re.findall(r'"(.*)"', block)).replace('\\"', '"') for block in blocks}


def test_admin_messages_match_django_catalog():
    known = _contrib_msgids("admin") | _contrib_msgids("auth")
    for msgid in admin_messages.ADMIN_MESSAGES:
        assert msgid in known, msgid
    source = Path(admin_messages.__file__).read_text(encoding="utf-8")
    pairs = re.findall(r'ngettext_lazy\(\s*"([^"]+)",\s*"([^"]+)"', source)
    assert len(pairs) == len(admin_messages.ADMIN_PLURAL_MESSAGES)
    for singular, plural in pairs:
        assert singular in known, singular
        assert plural in known, plural
