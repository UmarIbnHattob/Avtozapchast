from .models import published_release_exists
from .utils import is_native_app


def _android_apk_available():
    return published_release_exists()


def mobile(request):
    """Shablonlar uchun: sahifa native ilova (Capacitor) ichida ochilganmi va mijoz Android ilovasi (APK)
    e'lon qilinganmi (chaqiriladigan — faqat shablon ishlatganda va keshdan hisoblanadi)."""
    return {"IN_APP": is_native_app(request), "ANDROID_APK_AVAILABLE": _android_apk_available}
