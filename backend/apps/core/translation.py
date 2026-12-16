from modeltranslation.translator import TranslationOptions, register

from .models import BusinessSettings, Holiday, Region


@register(BusinessSettings)
class BusinessSettingsTranslation(TranslationOptions):
    fields = ("working_hours", "payment_instructions")


@register(Holiday)
class HolidayTranslation(TranslationOptions):
    fields = ("name",)


@register(Region)
class RegionTranslation(TranslationOptions):
    fields = ("name",)
