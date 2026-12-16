from .utils import is_native_app


def mobile(request):
    """Shablonlar uchun: sahifa native ilova (Capacitor) ichida ochilganmi."""
    return {"IN_APP": is_native_app(request)}
