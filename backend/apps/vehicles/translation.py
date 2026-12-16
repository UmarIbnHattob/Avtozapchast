from modeltranslation.translator import TranslationOptions, register

from .models import VehicleType


@register(VehicleType)
class VehicleTypeTranslation(TranslationOptions):
    fields = ("name",)
