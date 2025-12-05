# apps/bots/models.py
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.accounts.models import BaseModel
from apps.bots.models import Bot


class Call(BaseModel):
    """Stores metadata for voice calls made using bots"""

    STATUS_CHOICES = (
        ("ANSWERED", "Answered"),
        ("CONNECTED", "Connected"),
    )

    initiator_user = models.ForeignKey(
        "accounts.User",
        on_delete=models.CASCADE,
        related_name="initiated_calls",
        help_text=_("User who initiated the call"),
    )
    bot = models.ForeignKey(
        Bot,
        on_delete=models.CASCADE,
        related_name="call_history",
        help_text=_("Bot used for the call"),
    )
    called_number = models.CharField(
        max_length=20, help_text=_("Phone number called"), blank=False
    )
    receiver_name = models.CharField(
        max_length=100, help_text=_("Name of the receiver"), blank=True
    )
    call_start_time = models.DateTimeField(
        auto_now_add=True, help_text=_("When the call started")
    )
    call_end_time = models.DateTimeField(
        null=True, blank=True, help_text=_("When the call ended")
    )
    duration = models.IntegerField(default=0, help_text=_("Call duration in seconds"))
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        null=True,
        blank=True,
        help_text=_("Status of the call"),
    )
    transcript = models.TextField(
        blank=True, help_text=_("Text transcript of the call, if available")
    )
    recording_url = models.URLField(
        blank=True, help_text=_("URL to the call recording, if available")
    )
    call_language = models.CharField(
        max_length=10,
        blank=True,
        help_text=_("Language used during the call"),
    )

    def __str__(self):
        return (
            f"Call to {self.called_number} by {self.bot.name} at {self.call_start_time}"
        )
