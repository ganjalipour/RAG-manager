from rest_framework import serializers

from .models import Bot


class BotSerializer(serializers.ModelSerializer):
    default_language_display = serializers.CharField(
        source="get_default_language_display", read_only=True
    )

    class Meta:
        model = Bot
        fields = [
            "id",
            "name",
            "company_name",
            "description",
            "default_language",
            "default_language_display",
            "additional_languages",
            "system_prompt",
            "first_message",
            "agent_config",
            "created_at",
            "updated_at",
        ]
