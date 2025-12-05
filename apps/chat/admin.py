# apps/chat/admin.py
from django.contrib import admin

from .models import ChatHistory, Conversation, Message


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    readonly_fields = ("created_at",)


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("bot", "platform", "created_at", "is_deleted")
    list_filter = ("platform", "bot", "is_deleted")
    search_fields = ("bot__name", "platform__name")
    inlines = [MessageInline]


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("conversation", "content", "is_bot", "created_at", "is_deleted")
    list_filter = ("is_bot", "conversation__platform", "is_deleted")
    search_fields = ("content", "conversation__bot__name")
    readonly_fields = ("created_at",)


@admin.register(ChatHistory)
class ChatHistoryAdmin(admin.ModelAdmin):
    list_display = ("bot", "user_message", "created_at", "is_deleted")
    list_filter = ("bot", "is_deleted")
    search_fields = ("bot__name", "user_message", "bot_response")
    readonly_fields = ("created_at",)
