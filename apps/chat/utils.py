import base64
import os
from datetime import timedelta
from tempfile import NamedTemporaryFile
from uuid import uuid4

import requests
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils import timezone
from openai import OpenAI

from config import settings
from logger import LOG

from .models import Conversation, Message


def get_or_create_conversation(bot, recipient_number, platform):
    """Get the existing conversation or create a new one based on time threshold."""

    timeout_minutes = int(getattr(settings, "CONVERSATION_TIMEOUT_MINUTES", 60))
    threshold = timezone.now() - timedelta(minutes=timeout_minutes)

    # Try to find the last message for this bot and recipient
    last_message = (
        Message.objects.filter(
            conversation__bot=bot, conversation__recipient_number=recipient_number
        )
        .order_by("-created_at")
        .first()
    )

    if last_message:
        # If the last message is recent enough, continue the conversation
        if last_message.created_at >= threshold:
            return last_message.conversation

    # Otherwise, create a new conversation
    new_conversation = Conversation.objects.create(
        platform=platform, bot=bot, recipient_number=recipient_number
    )
    return new_conversation


def transcribe_audio_file(audio_content: bytes) -> str:
    """Transcribe audio content using OpenAI Whisper API."""
    client = OpenAI()

    try:
        with NamedTemporaryFile(suffix=".ogg", delete=True) as temp_audio:
            temp_audio.write(audio_content)
            temp_audio.flush()
            # Re-open the file for reading as required
            with open(temp_audio.name, "rb") as f:
                response = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=f,
                    response_format="text",
                    language="tr",
                )
                return response  # returns plain text
    except Exception as e:
        from logger import LOG

        LOG.error(f"Transcription failed: {str(e)}")
        return "[Ses çözümlenemedi]"


def store_audio(content, phone_number, mime_type):
    filename = f"voice_messages/{phone_number}_{uuid4().hex}.ogg"
    path = default_storage.save(filename, ContentFile(content))
    # print(f"{default_storage.url(path)= }")
    return default_storage.url(path)


def fetch_audio_from_gcs(filename: str) -> str:
    from google.cloud import storage

    client = storage.Client.from_service_account_json(
        settings.GOOGLE_APPLICATION_CREDENTIALS
    )
    bucket = client.bucket(settings.GCLOUD_STORAGE_BUCKET)

    blob = bucket.blob(f"voice_messages/{filename}")

    local_dir = os.path.join(
        settings.BASE_DIR, "storage", "chatbots_files", "voice_messages"
    )
    os.makedirs(local_dir, exist_ok=True)

    local_path = os.path.join(local_dir, filename)

    if not os.path.exists(local_path):
        blob.download_to_filename(local_path)
    # print(f"{local_path= }")

    return local_path


def handle_audio_message(message_data, access_token, phone_number):
    """
    Downloads the audio, transcribes it, stores it, and returns:
    - message_text (transcription)
    - audio_url (stored path)
    """
    try:
        media_id = message_data["audio"]["id"]

        # Step 1: Get audio download URL
        media_url = f"https://graph.facebook.com/v23.0/{media_id}"
        media_response = requests.get(
            media_url,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        file_url = media_response.json().get("url")

        # Step 2: Download audio file
        audio_response = requests.get(
            file_url,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        audio_content = audio_response.content

        # Step 3: Transcribe
        try:
            message_text = transcribe_audio_file(audio_content)
        except Exception as e:
            LOG.error(f"Audio transcription failed: {e}")
            message_text = "[Ses çözümlenemedi]"

        # Step 4: Store audio file
        try:
            audio_url = store_audio(audio_content, phone_number, mime_type="audio/ogg")
        except Exception as e:
            LOG.error(f"Audio storage failed: {e}")
            audio_url = None

        return message_text, audio_url

    except Exception as e:
        LOG.error(f"Audio handling failed: {e}")
        return "[Ses çözümlenemedi]", None


def store_image(image_bytes: bytes, conversation_id: int, filename: str) -> str:
    """
    Save raw image bytes and return the URL.
    You can swap out the storage backend (S3, local,etc.).
    """
    # example: local Media folder
    unique_name = f"image_messages/{conversation_id}/{uuid4().hex}_{filename}"
    content = ContentFile(content=image_bytes, name=filename)
    saved_path = default_storage.save(unique_name, content)
    return default_storage.url(saved_path)


def analyze_image_and_caption(image_bytes: bytes, user_caption: str) -> str:
    """
    Analyze image + caption with GPT-4o. If no caption, default reply language is Turkish.
    """
    try:
        client = OpenAI()
        b64_image = base64.b64encode(image_bytes).decode("utf-8")

        # Build the text part of the prompt
        if user_caption:
            prompt_text = (
                f"The user sent this image with the following text: '{user_caption}'. "
                "Please answer their implied question or describe the image based on their language."
            )
        else:
            prompt_text = (
                "Please describe this image in detail in Turkish. "
                "Mention objects, text, people, and environment."
            )

        response = client.chat.completions.create(
            model=settings.OPENAI_IMAGE_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt_text},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{b64_image}"},
                        },
                    ],
                }
            ],
            max_tokens=500,
        )

        return response.choices[0].message.content

    except Exception as e:
        LOG.error(f"Image analysis failed: {str(e)}")
        return "[Görüntü çözümlenemedi]"


def handle_image_message(message_data, access_token, phone_number):
    try:
        media_id = message_data["image"]["id"]
        media_url = f"https://graph.facebook.com/v23.0/{media_id}"
        resp = requests.get(
            media_url, headers={"Authorization": f"Bearer {access_token}"}
        )
        file_url = resp.json().get("url")
        image_resp = requests.get(
            file_url, headers={"Authorization": f"Bearer {access_token}"}
        )
        image_bytes = image_resp.content

        user_caption = message_data["image"].get("caption", "")

        image_url = store_image(image_bytes, phone_number, f"{media_id}.jpg")
        message_text = analyze_image_and_caption(image_bytes, user_caption)

        return message_text, image_url

    except Exception as e:
        LOG.error(f"Image handling failed: {e}")
        return "[Görüntü çözümlenemedi]", None
