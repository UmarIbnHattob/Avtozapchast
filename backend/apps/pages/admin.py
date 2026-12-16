from django.contrib import admin
from modeltranslation.admin import TranslationAdmin

from .models import Page


@admin.register(Page)
class PageAdmin(TranslationAdmin):
    list_display = ("title", "slug", "is_published", "is_draft_notice", "updated_at")
    list_editable = ("is_published", "is_draft_notice")
