from django.conf import settings


def is_native_app(request) -> bool:
    """Native ilova (Capacitor WebView) `appendUserAgent` orqali UA oxiriga `AutozapchastApp/<versiya>` qo'shadi."""
    ua = request.META.get("HTTP_USER_AGENT", "")
    return settings.MOBILE_APP_UA_TOKEN in ua
