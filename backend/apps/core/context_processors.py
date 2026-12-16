from django.conf import settings

from .models import BusinessSettings


def site(request):
    return {
        "biz": BusinessSettings.get(),
        "SITE_DOMAIN": settings.SITE_DOMAIN,
        "SITE_URL": settings.SITE_URL,
        "TELEGRAM_BOT_USERNAME": settings.TELEGRAM_BOT_USERNAME,
        "LANGUAGE_SHORT_NAMES": settings.LANGUAGE_SHORT_NAMES,
    }
