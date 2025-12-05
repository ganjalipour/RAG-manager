import json
import os
import traceback
from collections import defaultdict
from datetime import timedelta
from urllib.parse import urlparse

from django.db.models import Count
from django.http import FileResponse, HttpResponseNotFound, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from apps.bots.models import Bot, BotIntegration
from apps.chat.models import Conversation, Message
from apps.chat.summary_generator import SummaryEmotionGenerator
from apps.chat.utils import get_or_create_conversation
from apps.platforms.models import PlatformCredential
from logger import LOG

from ..bots.views import get_bot_response
from .utils import fetch_audio_from_gcs


def format_duration(td: timedelta) -> str:
    total_seconds = int(td.total_seconds())
    minutes, seconds = divmod(total_seconds, 60)
    if minutes > 0:
        return f"{minutes} min {seconds} sec"
    return f"{seconds} sec"


def chat_dashboard_view(request, bot_id=None, conversation_id=None):
    bots = (
        Bot.objects.filter(
            created_by=request.user, conversation__recipient_number__isnull=False
        )
        .exclude(conversation__recipient_number="")
        .annotate(total_conversations=Count("conversation", distinct=True))
        .distinct()
    )

    grouped_conversations = defaultdict(list)
    chat_messages = None
    convo_start = convo_end = convo_duration = None

    if bot_id:
        conversations = (
            Conversation.objects.filter(
                bot_id=bot_id,
                bot__created_by=request.user,
                recipient_number__isnull=False,
            )
            .exclude(recipient_number="")
            .order_by("-updated_at")
        )

        for convo in conversations:
            grouped_conversations[convo.recipient_number].append(convo)

        if conversation_id:
            chat_messages = Message.objects.filter(
                conversation_id=conversation_id
            ).order_by("created_at")

            if chat_messages.exists():
                convo_start = chat_messages.first().created_at
                convo_end = chat_messages.last().created_at
                raw_duration = convo_end - convo_start
                convo_duration = format_duration(raw_duration)

    return render(
        request,
        "chat/chat_dashboard.html",
        {
            "bots": bots,
            "selected_bot_id": int(bot_id) if bot_id else None,
            "grouped_conversations": dict(grouped_conversations),
            "chat_messages": chat_messages,
            "active_conversation_id": int(conversation_id) if conversation_id else None,
            "conversation_start": convo_start,
            "conversation_end": convo_end,
            "conversation_duration": convo_duration,
        },
    )


@csrf_exempt
@require_POST
def generate_summary_view(request, conversation_id):
    try:
        convo = Conversation.objects.get(id=conversation_id)

        if convo.summary:
            return JsonResponse({"summary": convo.summary, "cached": True})

        print(f"Generating summary for conversation {conversation_id}...")

        generator = SummaryEmotionGenerator(convo)
        result = generator.generate()

        # Save the result
        convo.summary = result
        convo.save()

        return JsonResponse({"summary": result, "cached": False})

    except Exception as e:
        traceback.print_exc()
        return JsonResponse({"error": str(e)}, status=500)


def serve_audio(request):
    file_url = request.GET.get("url")
    if not file_url:
        return HttpResponseNotFound("Missing audio URL")

    # Extract filename from URL
    parsed = urlparse(file_url)
    filename = os.path.basename(parsed.path)

    try:
        local_path = fetch_audio_from_gcs(filename)
        return FileResponse(open(local_path, "rb"), content_type="audio/ogg")
    except Exception as e:
        from logger import LOG

        LOG.error(f"Failed to serve audio: {str(e)}")
        return HttpResponseNotFound("Audio file not found")


@csrf_exempt
def webchat_api(request):
    if request.method != "POST":
        return JsonResponse({"error": "Method not allowed"}, status=405)

    try:
        # Get API key from header
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return JsonResponse(
                {"error": "Missing or invalid Authorization header"}, status=401
            )

        api_key = auth_header.split("Bearer ")[-1]

        # Parse JSON
        data = json.loads(request.body)
        bot_id = data.get("bot_id")
        user_message = data.get("message")
        sender_id = data.get("sender_id", "web_user")

        if not bot_id or not user_message:
            return JsonResponse({"error": "Missing required fields"}, status=400)

        # Validate bot and integration
        bot = Bot.objects.get(id=bot_id)
        integration = BotIntegration.objects.filter(bot=bot).first()
        if not integration:
            return JsonResponse({"error": "Bot not linked to any platform"}, status=400)

        # Validate API key
        matching_cred = PlatformCredential.objects.filter(
            platform_instance=integration.platform_instance,
            credential_definition__key_name="web_api_key",
            value=api_key,
        ).first()

        if not matching_cred:
            return JsonResponse({"error": "Invalid API key"}, status=403)

        platform = integration.platform_instance.platform
        conversation = get_or_create_conversation(bot, sender_id, platform)

        Message.objects.create(
            conversation=conversation,
            content=user_message,
            is_bot=False,
            message_type="text",
        )

        bot_reply = get_bot_response(user_message, bot_id, sender_id)

        Message.objects.create(
            conversation=conversation,
            content=bot_reply,
            is_bot=True,
            message_type="text",
        )

        return JsonResponse(
            {
                "reply": bot_reply,
                "conversation_id": conversation.id,
                "timestamp": timezone.now().isoformat(),
            }
        )

    except Bot.DoesNotExist:
        return JsonResponse({"error": "Bot not found"}, status=404)
    except Exception as e:
        from logger import LOG

        LOG.error(f"Webchat error: {str(e)}")
        return JsonResponse({"error": "Internal server error"}, status=500)


@csrf_exempt
def web_chat_handler(request):
    if request.method != "POST":
        return JsonResponse({"error": "Only POST allowed"}, status=405)

    try:
        # Read Authorization header
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return JsonResponse(
                {"error": "Missing or invalid Authorization header"}, status=401
            )

        api_key = auth_header.split("Bearer ")[-1]

        data = json.loads(request.body)
        user_id = data.get("user_id")
        message_text = data.get("message")

        if not user_id or not message_text:
            return JsonResponse({"error": "Missing fields"}, status=400)

        # Step 1: Validate API key
        cred = (
            PlatformCredential.objects.filter(
                credential_definition__key_name="web_api_key",
                value=api_key,
                platform_instance__platform__name="Web",
            )
            .select_related("platform_instance")
            .first()
        )

        if not cred:
            return JsonResponse({"error": "Invalid API key"}, status=403)

        platform_instance = cred.platform_instance

        # Step 2: Get associated bot
        integration = BotIntegration.objects.filter(
            platform_instance=platform_instance
        ).first()
        if not integration:
            return JsonResponse(
                {"error": "No bot linked to platform instance"}, status=404
            )

        bot = integration.bot

        # Step 3: Process and respond
        bot_response = get_bot_response(message_text, bot.id, user_id)

        # Step 4: Save messages
        platform = platform_instance.platform
        conversation = get_or_create_conversation(bot, user_id, platform)

        Message.objects.create(
            conversation=conversation,
            content=message_text,
            is_bot=False,
            message_type="text",
        )

        Message.objects.create(
            conversation=conversation,
            content=bot_response,
            is_bot=True,
            message_type="text",
        )

        return JsonResponse({"response": bot_response})

    except Exception as e:
        LOG.error(f"Web chat handler error: {str(e)}")
        return JsonResponse({"error": "Internal server error"}, status=500)
