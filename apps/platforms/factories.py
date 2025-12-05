# apps/platforms/factories.py
import factory
from factory.django import DjangoModelFactory

from apps.platforms.models import Platform, PlatformCredentialDefinition


class PlatformFactory(DjangoModelFactory):
    class Meta:
        model = Platform

    name = factory.Sequence(lambda n: f"Platform {n}")
    description = factory.Faker("text")
    is_active = True


class WhatsAppPlatformFactory(PlatformFactory):
    name = "WhatsApp"
    description = "WhatsApp Business API Platform"


class TelegramPlatformFactory(PlatformFactory):
    name = "Telegram"
    description = "Telegram Bot API Platform"


class WebPlatformFactory(PlatformFactory):
    name = "Web"
    description = "Custom Web Chat Platform for embeddable widgets"


class InstagramPlatformFactory(PlatformFactory):
    name = "Instagram"
    description = "Instagram Messaging Platform"


class PlatformCredentialDefinitionFactory(DjangoModelFactory):
    class Meta:
        model = PlatformCredentialDefinition

    platform = factory.SubFactory(PlatformFactory)
    key_name = factory.Sequence(lambda n: f"credential_{n}")
    description = factory.Faker("text")
    is_required = True
    is_secret = False
    validation_regex = ""


def create_whatsapp_platform():
    platform = WhatsAppPlatformFactory()

    # Create WhatsApp credential definitions
    PlatformCredentialDefinitionFactory(
        platform=platform,
        key_name="api_key",
        description="WhatsApp Business API Key",
        is_secret=True,
    )
    PlatformCredentialDefinitionFactory(
        platform=platform,
        key_name="phone_number",
        description="WhatsApp Business Phone Number",
        validation_regex=r"^\+?1?\d{9,15}$",
    )
    PlatformCredentialDefinitionFactory(
        platform=platform,
        key_name="webhook_url",
        description="Webhook URL for receiving messages",
        validation_regex=r"^https?:\/\/.+",
    )

    return platform


def create_telegram_platform():
    platform = TelegramPlatformFactory()

    # Create Telegram credential definitions
    PlatformCredentialDefinitionFactory(
        platform=platform,
        key_name="bot_token",
        description="Telegram Bot API Token",
        is_secret=True,
    )
    PlatformCredentialDefinitionFactory(
        platform=platform,
        key_name="webhook_url",
        description="Webhook URL for receiving updates",
        validation_regex=r"^https?:\/\/.+",
    )

    return platform


def create_web_platform():
    platform = WebPlatformFactory()

    PlatformCredentialDefinition.objects.create(
        platform=platform,
        key_name="web_api_key",
        description="API Key for authenticating web chat",
        is_secret=True,
        is_required=True,
    )

    return platform


def create_instagram_platform():
    platform = InstagramPlatformFactory()

    PlatformCredentialDefinitionFactory(
        platform=platform,
        key_name="access_token",
        description="Access Token for Instagram Messenger",
        is_secret=True,
    )

    PlatformCredentialDefinitionFactory(
        platform=platform,
        key_name="instagram_business_id",
        description="Instagram Business ID for receiving webhooks",
        is_required=True,
    )

    PlatformCredentialDefinitionFactory(
        platform=platform,
        key_name="webhook_url",
        description="Webhook URL to receive Instagram messages",
        validation_regex=r"^https?:\/\/.+",
    )

    return platform
