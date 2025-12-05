# apps/chat/models.py
from django.db import models

from apps.accounts.models import BaseModel


class Conversation(BaseModel):
    """Conversation model"""

    platform = models.ForeignKey("platforms.Platform", on_delete=models.DO_NOTHING)
    bot = models.ForeignKey(
        "bots.Bot", on_delete=models.SET_NULL, null=True, blank=True
    )
    recipient_number = models.CharField(max_length=20, null=True, blank=True)
    summary = models.TextField(null=True, blank=True)
    deleted_bot_name = models.CharField(max_length=255, null=True, blank=True)

    def __str__(self):
        if self.bot:
            return f"{self.bot.name} - {self.platform.name} - {self.recipient_number}"
        return f"Deleted Bot ({self.deleted_bot_name}) - {self.platform.name} - {self.recipient_number}"


class Message(BaseModel):
    """Message model"""

    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="messages"
    )
    content = models.TextField()
    is_bot = models.BooleanField(default=False)
    message_type = models.CharField(
        max_length=10,
        choices=[
            ("text", "Text"),
            ("voice", "Voice"),
            ("image", "Image"),  # ← new
        ],
        default="text",
    )
    audio_url = models.URLField(blank=True, null=True)  # for voice message
    transcription = models.TextField(blank=True, null=True)
    image_url = models.URLField(blank=True, null=True)

    def __str__(self):
        return f"{self.conversation.bot.name} - {self.created_at}"


class ChatHistory(BaseModel):
    """Historical chat records"""

    bot = models.ForeignKey(
        "bots.Bot", on_delete=models.CASCADE, related_name="chat_history"
    )
    user_message = models.TextField()
    bot_response = models.TextField()
    recipient_number = models.CharField(max_length=20, null=True, blank=True)

    class Meta:
        verbose_name_plural = "Chat histories"
