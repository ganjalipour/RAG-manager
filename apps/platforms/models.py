# apps/platforms/models.py
from django.db import models

from apps.accounts.models import BaseModel


class Platform(BaseModel):
    """
    Represents a messaging platform (e.g., WhatsApp, Telegram, Webchat)
    """

    name = models.CharField(max_length=255, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class PlatformCredentialDefinition(BaseModel):
    """
    Defines required credentials for each platform (e.g., API key, webhook URL)
    """

    platform = models.ForeignKey(
        Platform, on_delete=models.CASCADE, related_name="credential_definitions"
    )
    key_name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    is_required = models.BooleanField(default=True)
    is_secret = models.BooleanField(
        default=False, help_text="If True, value will be encrypted and masked in UI"
    )
    validation_regex = models.CharField(
        max_length=255,
        blank=True,
        help_text="Regular expression to validate credential format",
    )

    class Meta:
        unique_together = ["platform", "key_name"]
        ordering = ["platform", "key_name"]

    def __str__(self):
        return f"{self.platform.name} - {self.key_name}"


class PlatformInstance(BaseModel):
    """
    Represents a specific instance of a platform configured by a company
    (e.g., a specific WhatsApp Business Account)
    """

    platform = models.ForeignKey(Platform, on_delete=models.CASCADE)
    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE)
    name = models.CharField(
        max_length=255,
        help_text="Friendly name for this instance (e.g., 'Sales WhatsApp')",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = ["platform", "company", "name"]

    def __str__(self):
        return f"{self.company.name} - {self.platform.name} - {self.name}"


class PlatformCredential(BaseModel):
    """
    Stores the actual credential values for a platform instance
    """

    platform_instance = models.ForeignKey(
        PlatformInstance, on_delete=models.CASCADE, related_name="credentials"
    )
    credential_definition = models.ForeignKey(
        PlatformCredentialDefinition, on_delete=models.CASCADE
    )
    value = models.CharField(max_length=255)

    class Meta:
        unique_together = ["platform_instance", "credential_definition"]

    def __str__(self):
        return f"{self.platform_instance} - {self.credential_definition.key_name}"
