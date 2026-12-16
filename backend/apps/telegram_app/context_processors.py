from .utils import is_mini_app


def mini_app(request):
    """Shablonlar uchun: sessiya Telegram Mini App ichida ochilganmi (Telegram skripti va `data-tg` belgisi)."""
    return {"TG_MINI_APP": is_mini_app(request)}
