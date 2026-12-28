"""Avtomatik eslatmalar jurnali — bitta narsa haqida takror-takror yozib yubormaslik uchun."""

from django.db import models
from django.utils.translation import gettext_lazy as _


class ReminderLog(models.Model):
    class Kind(models.TextChoices):
        NEW_INQUIRY = "new_inquiry", _("New request without an answer")
        REVIEW = "review", _("Request under review for a long time")
        ORDER_CONFIRM = "order_confirm", _("Order to confirm")
        PAYMENT_CLAIM = "payment_claim", _("Payment to check")
        QUOTE_FOLLOWUP = "quote_followup", _("Customer has not answered the prices")
        QUOTE_EXPIRY = "quote_expiry", _("Prices are about to expire")

    kind = models.CharField(_("type"), max_length=20, choices=Kind.choices)
    object_id = models.PositiveBigIntegerField(_("object ID"))
    count = models.PositiveSmallIntegerField(_("times sent"), default=0)
    last_sent_at = models.DateTimeField(_("last sent"))

    class Meta:
        ordering = ["-last_sent_at"]
        constraints = [models.UniqueConstraint(fields=["kind", "object_id"], name="reminder_once_per_object")]
        verbose_name = _("reminder")
        verbose_name_plural = _("reminders")

    def __str__(self):
        return f"{self.get_kind_display()} #{self.object_id} × {self.count}"
