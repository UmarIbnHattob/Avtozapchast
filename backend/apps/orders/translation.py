from modeltranslation.translator import TranslationOptions, register

from .models import PaymentQR


@register(PaymentQR)
class PaymentQRTranslation(TranslationOptions):
    fields = ("title", "note")
