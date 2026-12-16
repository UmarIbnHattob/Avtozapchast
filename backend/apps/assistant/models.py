"""AI chaqiruvlari jurnali: xarajat hisobi va oylik byudjet chegarasi uchun (docs/10 §7.4).

Matn (yetkazib beruvchi xabari) va javob saqlanmaydi — faqat raqamlar: token, taxminiy narx, kechikish.
"""

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class AITask(models.TextChoices):
    SUPPLIER_PARSE = "supplier_parse", _("Supplier message parsing")
    PART_NORMALIZE = "part_normalize", _("Part description normalization")


class AIUsage(models.Model):
    created_at = models.DateTimeField(_("time"), default=timezone.now, db_index=True)
    date = models.DateField(_("date"), default=timezone.localdate, db_index=True)
    task = models.CharField(_("task"), max_length=32, choices=AITask.choices)
    provider = models.CharField(_("provider"), max_length=100, blank=True)
    model = models.CharField(_("model"), max_length=100, blank=True)
    input_tokens = models.PositiveIntegerField(_("input tokens"), default=0)
    output_tokens = models.PositiveIntegerField(_("output tokens"), default=0)
    estimated_cost_usd = models.DecimalField(_("estimated cost, USD"), max_digits=12, decimal_places=6, default=0)
    success = models.BooleanField(_("success"), default=False)
    latency_ms = models.PositiveIntegerField(_("latency, ms"), default=0)
    error = models.CharField(_("error"), max_length=200, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("AI call")
        verbose_name_plural = _("AI calls")

    def __str__(self):
        return f"{self.date} {self.get_task_display()} {self.model} ${self.estimated_cost_usd}"
