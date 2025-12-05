from django.core.management.base import BaseCommand

from apps.platforms.factories import (
    create_instagram_platform,
    create_telegram_platform,
    create_web_platform,
    create_whatsapp_platform,
)


class Command(BaseCommand):
    help = "Creates default platform configurations for WhatsApp, Instagram, Telegram, and Web Chat"

    def handle(self, *args, **kwargs):
        # Create WhatsApp platform
        try:
            whatsapp = create_whatsapp_platform()
            self.stdout.write(
                self.style.SUCCESS(
                    f"Successfully created WhatsApp platform with {whatsapp.credential_definitions.count()} credential definitions"
                )
            )
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f"Failed to create WhatsApp platform: {str(e)}")
            )
            # Create Instagram platform
        try:
            instagram = create_instagram_platform()
            self.stdout.write(
                self.style.SUCCESS(
                    f"Successfully created Instagram platform with {instagram.credential_definitions.count()} credential definitions"
                )
            )
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f"Failed to create Instagram platform: {str(e)}")
            )

        # Create Telegram platform
        try:
            telegram = create_telegram_platform()
            self.stdout.write(
                self.style.SUCCESS(
                    f"Successfully created Telegram platform with {telegram.credential_definitions.count()} credential definitions"
                )
            )
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f"Failed to create Telegram platform: {str(e)}")
            )

        # Create Web platform
        try:
            web = create_web_platform()
            self.stdout.write(
                self.style.SUCCESS(
                    f"Successfully created Web platform with {web.credential_definitions.count()} credential definitions"
                )
            )
        except Exception as e:
            self.stdout.write(
                self.style.ERROR(f"Failed to create Web platform: {str(e)}")
            )
