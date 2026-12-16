"""Responsive audit uchun sinov ma'lumotlari (FAQAT dev bazada!) va sessiya cookie'lari.

Ishlatish:  cd backend && python manage.py shell < ../scripts/audit_fixtures.py > /tmp/audit.json
Natija (JSON): narx berilgan so'rov tokeni, buyurtma tokeni, mijoz va menejer sessiya kalitlari, ID lar.
"""

import datetime as dt
import json
import sys

from django.conf import settings
from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY, get_user_model
from django.contrib.sessions.backends.db import SessionStore
from django.utils import timezone

from apps.core.models import Region
from apps.customers.models import Customer
from apps.inquiries.models import Inquiry, InquiryItem, Quote
from apps.orders.models import Order

assert settings.DEBUG, "Faqat dev muhitida (DEBUG=1) ishga tushiring"

region = Region.objects.order_by("sort_order").first()
customer, _ = Customer.objects.get_or_create(
    phone="+998900000099", defaults={"name": "Audit Konstantinovich Long-Surname-Testov", "region": region}
)

inq = Inquiry.objects.filter(customer=customer, manager_note="AUDIT").first()
if inq is None:
    inq = Inquiry.objects.create(
        customer=customer,
        manager_note="AUDIT",
        status=Inquiry.Status.QUOTED,
        vin="WDB2110421A123456",
        vehicle_text="Mercedes-Benz E-Klasse W211 E 320 CDI 4MATIC Т-Модель (универсал)",
        year=2006,
        region=region,
        customer_comment="Нужна оригинальная деталь, желательно с гарантией. Электроусилительрулевогоуправлениясверхдлинноеслово",
        quoted_at=timezone.now(),
    )
    names = [
        "Электрогидроусилитель рулевого управления в сборе (насос ЭГУР)",
        "Датчик положения коленчатого вала",
        "Fara chap tomonga (old) LED Adaptive Highbeam Assist",
    ]
    for n, name in enumerate(names, 1):
        item = InquiryItem.objects.create(inquiry=inq, name=name, part_number=f"A2114600{n}00", quantity=n)
        for kind, brand, price in (("original", "Mercedes-Benz", 12_450_000 * n), ("analog", "LEMFÖRDER", 6_300_000 * n), ("used", "Б/У разборка Дубай", 3_100_000)):
            Quote.objects.create(
                item=item, kind=kind, brand_name=brand, part_number=f"A21146{n}0{len(brand)}", sale_price=price,
                lead_time_min=7, lead_time_max=14, valid_until=timezone.localdate() + dt.timedelta(days=5),
                note="Поставка из ОАЭ, проверено по VIN" if kind != "used" else "",
            )

order = Order.objects.order_by("-id").first()


def session_for(data):
    s = SessionStore()
    for k, v in data.items():
        s[k] = v
    s.create()
    return s.session_key


# 404 sahifa: DEBUG=1 da Django texnik sahifasini ko'rsatadi — audit uchun bizning 404.html ni alohida beramiz
from django.template.loader import render_to_string  # noqa: E402
from django.test import RequestFactory  # noqa: E402
from django.utils import translation  # noqa: E402

pages_404 = {}
for code, _name in settings.LANGUAGES:
    with translation.override(code):
        req = RequestFactory().get("/bunday-sahifa-yoq/")
        req.customer = None
        req.session = {}
        pages_404[code] = render_to_string("404.html", request=req)

User = get_user_model()
manager = User.objects.filter(username="demo_manager").first() or User.objects.filter(is_staff=True).first()
out = {
    "inquiry_token": inq.token,
    "inquiry_id": inq.pk,
    "order_token": order.token if order else None,
    "order_id": order.pk if order else None,
    "quote_id": Quote.objects.filter(item__inquiry=inq).first().pk,
    "page404": pages_404,
    "customer_session": session_for({"customer_id": customer.pk}),
    "manager_session": session_for(
        {
            SESSION_KEY: str(manager.pk),
            BACKEND_SESSION_KEY: "django.contrib.auth.backends.ModelBackend",
            HASH_SESSION_KEY: manager.get_session_auth_hash(),
        }
    ),
}
sys.stdout.write("AUDIT_JSON=" + json.dumps(out) + "\n")
