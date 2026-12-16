"""Bot jarayonida Django'ni ishga tushirish (ORM, tarjimalar, sozlamalar)."""

import os
import sys
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_DIR / "backend"


def setup() -> None:
    """`backend/` ni import yo'liga qo'shadi va Django'ni sozlaydi (qayta chaqirilsa ham xavfsiz)."""
    for path in (str(BACKEND_DIR), str(REPO_DIR)):
        if path not in sys.path:
            sys.path.insert(0, path)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    # Bot asinxron ishlaydi, ORM esa faqat sync_to_async ichida chaqiriladi
    import django
    from django.apps import apps

    if not apps.ready:
        django.setup()
