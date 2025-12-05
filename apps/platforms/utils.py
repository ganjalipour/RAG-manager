# apps/platforms/utils.py

import secrets

from django.conf import settings

from apps.platforms.models import PlatformCredential


def generate_api_key(length=40):
    """Generates a secure random API key."""
    return secrets.token_urlsafe(length)


def get_example_curl(bot, platform_instance, request):
    api_key = (
        PlatformCredential.objects.filter(
            platform_instance=platform_instance,
            credential_definition__key_name="web_api_key",
        )
        .values_list("value", flat=True)
        .first()
    )

    domain = request.get_host()
    scheme = "https" if request.is_secure() else "http"
    full_url = f"{scheme}://{domain}/chat/api/webhook/"

    curl_command = f"""curl -X POST {full_url} \\
  -H "Authorization: Bearer {api_key}" \\
  -H "Content-Type: application/json" \\
  -d '{{
        "bot_id": {bot.id},
        "sender_id": "web_test_user",
        "message": "Hello from web!"
      }}'"""

    return curl_command
