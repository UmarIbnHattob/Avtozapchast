"""Gunicorn sozlamasi (ishchi papkadan avtomatik o'qiladi; buyruq qatoridagi parametrlar ustun).

Isitish: har bir worker mijoz qabul qilishdan oldin asosiy sahifalarni 4 tilda bir marta o'zi ochadi — shablonlar,
tarjimalar va URL'lar xotiraga tushadi. Busiz deploydan keyingi birinchi mijozlar sekin javob olardi.
O'chirish: GUNICORN_WARMUP=0.
"""

import os
import time


def post_worker_init(worker):
    if os.environ.get("GUNICORN_WARMUP", "1") == "0":
        return
    started = time.monotonic()
    try:
        from django.conf import settings
        from django.db import connections
        from django.test import Client
        from django.urls import reverse
        from django.utils import translation

        client = Client(raise_request_exception=False)
        host = settings.SITE_DOMAIN
        try:
            for code, _name in settings.LANGUAGES:
                with translation.override(code):
                    urls = [reverse(n) for n in ("pages:home", "catalog:list", "inquiries:create")]
                for url in urls:
                    client.get(url, HTTP_HOST=host, secure=True)
        finally:
            connections.close_all()  # so'rovlar boshqa oqimlarda (thread) — ular o'z ulanishini ochadi
        worker.log.info("Isitish tugadi: %.1f s", time.monotonic() - started)
    except Exception as exc:  # noqa: BLE001 — isitish ixtiyoriy, sayt baribir ishga tushadi
        worker.log.warning("Isitish bajarilmadi: %s", exc)
