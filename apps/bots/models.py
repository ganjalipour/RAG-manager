# apps/bots/models.py

from django.contrib.contenttypes.fields import GenericForeignKey
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.accounts.models import BaseModel
from apps.bots.utils import get_bot_file_path
from config import settings


class Bot(BaseModel):
    """Chatbot model with enhanced agent configuration"""

    LANGUAGE_CHOICES = [
        ("fa", "Persian"),
        ("ar", "Arabic"),
        ("en", "English"),
        ("tr", "Turkish")
    ]

    company = models.ForeignKey("accounts.Company", on_delete=models.CASCADE)
    created_by = models.ForeignKey("accounts.User", on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    company_name = models.CharField(
        max_length=255,
        default="",
        help_text=_(
            "Company name allocated for this bot. By default, it uses the company name "
            "from your account, but you can customize it if needed."
        ),
    )
    description = models.TextField(
        blank=True,
        help_text=_(
            "Describe your AI agent's purpose and capabilities "
            "(e.g., 'A customer support agent for a dental clinic that helps "
            "patients schedule appointments, answers common questions about "
            "services, and provides pre-visit instructions')"
        ),
    )

    # Language Configuration
    default_language = models.CharField(
        max_length=5,
        choices=LANGUAGE_CHOICES,
        default="en",
        help_text=_(
            "The primary language this agent will communicate in. "
            "This affects response generation and system behavior."
        ),
    )

    additional_languages = models.JSONField(
        default=list,
        blank=True,
        help_text=_(
            "Additional languages this agent can understand and respond in. "
            "Store as list of language codes (e.g., ['tr', 'es', 'fr','fa'])"
        ),
    )

    # Agent Behavior Configuration
    system_prompt = models.TextField(
        blank=True,
        help_text=_(
            "Define your agent's personality, role, and behavior guidelines. "
            "This system prompt shapes how the agent responds and interacts with users. "
            "Example: 'You are a friendly and professional customer service representative "
            "for ABC Dental Clinic. Always be empathetic, provide accurate information, "
            "and guide users toward booking appointments when appropriate.'"
        ),
    )

    first_message = models.TextField(
        blank=True,
        help_text=_(
            "The greeting message your agent will send when starting a new conversation. "
            "Make it welcoming and informative about what the agent can help with. "
            "Example: 'Hello! I'm your virtual assistant from ABC Dental Clinic. "
            "I can help you schedule appointments, answer questions about our services, "
            "and provide information about dental procedures. How can I assist you today?'"
        ),
    )

    # Advanced Configuration
    agent_config = models.JSONField(
        default=dict,
        blank=True,
        help_text=_(
            "Advanced agent configuration including tone settings, response style, "
            "conversation flow preferences, and other behavioral parameters"
        ),
    )

    class Meta:
        unique_together = ["company", "name"]

    def save(self, *args, **kwargs):
        if not self.company_id and hasattr(self, "created_by") and self.created_by:
            if not self.created_by.company:
                raise ValidationError(
                    "Cannot create bot: User has no associated company"
                )
            self.company = self.created_by.company

        # Auto-populate company_name if not set
        if not self.company_name and self.company:
            self.company_name = self.company.name

        self.clean()
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        # Skip validation if created_by isn't set yet
        if hasattr(self, "created_by") and self.created_by and self.company:
            if self.created_by.company != self.company:
                raise ValidationError("Bot must belong to the creator's company")

        # Validate language configuration
        if self.additional_languages and self.default_language:
            if self.default_language in self.additional_languages:
                raise ValidationError(
                    "Default language cannot be included in additional languages"
                )

        # Validate language codes
        valid_languages = [code for code, _ in self.LANGUAGE_CHOICES]
        if self.default_language and self.default_language not in valid_languages:
            raise ValidationError("Invalid default language code")

        if self.additional_languages:
            invalid_langs = [
                lang
                for lang in self.additional_languages
                if lang not in valid_languages
            ]
            if invalid_langs:
                raise ValidationError(
                    f"Invalid additional language codes: {', '.join(invalid_langs)}"
                )

    def get_supported_languages(self):
        """Get all supported languages (default + additional)"""
        languages = [self.default_language] if self.default_language else []
        if self.additional_languages:
            languages.extend(self.additional_languages)
        return list(set(languages))  # Remove duplicates

    def get_language_display_names(self):
        """Get display names for all supported languages"""
        supported_langs = self.get_supported_languages()
        lang_dict = dict(self.LANGUAGE_CHOICES)
        return [lang_dict.get(lang, lang) for lang in supported_langs]

    def supports_language(self, language_code):
        """Check if bot supports a specific language"""
        return language_code in self.get_supported_languages()

    def get_effective_system_prompt(self):
        """Get system prompt with language context"""
        base_prompt = self.system_prompt or "You are a helpful AI assistant."

        if len(self.get_supported_languages()) > 1:
            supported_langs = ", ".join(self.get_language_display_names())
            language_instruction = f" You can communicate in the following languages: {supported_langs}. Your default language is {self.get_default_language_display()}."
            return base_prompt + language_instruction

        return base_prompt

    def get_localized_first_message(self, language=None):
        """Get first message, potentially localized"""
        if not language:
            language = self.default_language

        # For now, return the stored first message
        # In the future, this could be enhanced with actual localization
        return (
            self.first_message
            or f"Hello! I'm {self.name}, your AI assistant. How can I help you today?"
        )

    def __str__(self):
        return f"{self.name} ({self.company.name})"


class BotIntegration(BaseModel):
    """
    Links a bot to a specific platform instance with additional configuration
    """

    bot = models.ForeignKey(Bot, on_delete=models.CASCADE, related_name="integrations")
    platform_instance = models.ForeignKey(
        "platforms.PlatformInstance", on_delete=models.CASCADE
    )
    is_active = models.BooleanField(default=True)
    webhook_url = models.URLField(
        blank=True, help_text="Generated webhook URL for this integration"
    )
    custom_config = models.JSONField(
        default=dict, blank=True, help_text="Additional platform-specific configuration"
    )

    class Meta:
        unique_together = ["bot", "platform_instance"]

    def __str__(self):
        return f"{self.bot.name} - {self.platform_instance}"


class BotFile(BaseModel):
    """Files associated with a bot"""

    bot = models.ForeignKey(Bot, related_name="files", on_delete=models.CASCADE)
    file = models.FileField(upload_to="bot_files/")

    def __str__(self):
        return f"{self.bot.name} - {self.file.name}"


class BotResource(BaseModel):
    """Base model for bot resources"""

    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(
        default=True,
        help_text=_("Whether this resource should be included in chat responses"),
    )
    content_type = models.CharField(
        max_length=50,
        choices=[
            ("TEXT", "Plain Text"),
            ("MARKDOWN", "Markdown"),
            ("HTML", "HTML"),
            ("PDF", "PDF Document"),
            ("CODE", "Code/Script"),
            ("DATA", "Structured Data"),
        ],
        help_text=_("Type of content stored in this resource"),
    )
    metadata = models.JSONField(
        default=dict, blank=True, help_text=_("Additional metadata about the resource")
    )
    last_synced = models.DateTimeField(
        null=True,
        blank=True,
        help_text=_("When the resource was last synchronized with its source"),
    )

    class Meta:
        abstract = True

    def __str__(self):
        return f"{self.bot.name} - {self.name}"


class FileResource(BotResource):
    """Resource stored as a file"""

    bot = models.ForeignKey(
        "Bot", on_delete=models.CASCADE, related_name="file_resources"
    )
    file = models.FileField(
        upload_to=get_bot_file_path,
        help_text=_("The actual file containing the resource content"),
        storage=None,  # Will be set dynamically
    )
    storage_url = models.URLField(
        null=True, blank=True, help_text=_("URL for cloud storage when applicable")
    )
    original_filename = models.CharField(
        max_length=255, help_text=_("Original name of the uploaded file")
    )
    file_size = models.BigIntegerField(
        help_text=_("Size of the file in bytes"), default=0
    )
    file_type = models.CharField(max_length=255, help_text=_("MIME type of the file"))

    def save(self, *args, **kwargs):
        if not self.original_filename and self.file:
            self.original_filename = self.file.name.split("/")[-1]
        if self.file:
            import mimetypes

            self.file_type = (
                mimetypes.guess_type(self.original_filename)[0]
                or "application/octet-stream"
            )

            # Set storage URL for production environment
            if settings.PROJECT_ENV == "prod" and not self.storage_url:
                self.storage_url = f"https://storage.googleapis.com/{settings.GCLOUD_STORAGE_BUCKET}/{self.file.name}"

        super().save(*args, **kwargs)


class LinkResource(BotResource):
    """Resource from a web URL that is scraped and stored"""

    bot = models.ForeignKey(
        "Bot", on_delete=models.CASCADE, related_name="link_resources"
    )
    url = models.URLField(
        help_text=_("Original URL where the content was scraped from")
    )
    content_file = models.FileField(
        upload_to="bot_resources/scraped/%Y/%m/%d/",
        help_text=_("File containing the scraped content"),
        blank=True,
    )
    last_checked = models.DateTimeField(
        null=True, blank=True, help_text=_("When the URL was last checked for changes")
    )
    http_status = models.IntegerField(
        null=True, blank=True, help_text=_("Last HTTP status code received")
    )
    scrape_status = models.CharField(
        max_length=50,
        choices=[
            ("PENDING", "Pending Scrape"),
            ("SUCCESS", "Successfully Scraped"),
            ("FAILED", "Scrape Failed"),
            ("NEEDS_UPDATE", "Update Required"),
        ],
        default="PENDING",
    )

    class Meta:
        indexes = [
            models.Index(fields=["url"]),
            models.Index(fields=["scrape_status"]),
        ]


class ResourceTag(BaseModel):
    """Tags for categorizing resources"""

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)

    def __str__(self):
        return self.name


class ResourceTagAssignment(BaseModel):
    """Many-to-many relationship between resources and tags"""

    content_type = models.ForeignKey(
        "contenttypes.ContentType", on_delete=models.CASCADE
    )
    object_id = models.PositiveIntegerField()
    resource = GenericForeignKey("content_type", "object_id")

    tag = models.ForeignKey(ResourceTag, on_delete=models.CASCADE)

    class Meta:
        unique_together = ["content_type", "object_id", "tag"]
        indexes = [
            models.Index(fields=["content_type", "object_id"]),
        ]


class ResourceVersion(BaseModel):
    """Tracks changes in resource content over time"""

    content_type = models.ForeignKey(
        "contenttypes.ContentType", on_delete=models.CASCADE
    )
    object_id = models.PositiveIntegerField()
    resource = GenericForeignKey("content_type", "object_id")

    version_number = models.PositiveIntegerField()
    content_file = models.FileField(
        upload_to="bot_resources/versions/%Y/%m/%d/",
        help_text=_("File containing this version of the resource"),
    )
    changes = models.TextField(
        blank=True, help_text=_("Description of changes in this version")
    )
    created_by = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL, null=True
    )

    class Meta:
        unique_together = ["content_type", "object_id", "version_number"]
        indexes = [
            models.Index(fields=["content_type", "object_id"]),
        ]

    def __str__(self):
        return f"{self.resource} - v{self.version_number}"


class Chunk(BaseModel):
    """Stores text chunks with their Weaviate UUIDs for chunk-level management"""

    # Relationship to resource through content types to support both FileResource and LinkResource
    content_type = models.ForeignKey(
        "contenttypes.ContentType", on_delete=models.CASCADE
    )
    object_id = models.PositiveIntegerField()
    resource = GenericForeignKey("content_type", "object_id")

    # Chunk data
    text = models.TextField(help_text=_("The text content of this chunk"))
    weaviate_uuid = models.UUIDField(
        help_text=_("UUID of this chunk in Weaviate vector database"), db_index=True
    )
    chunk_index = models.PositiveIntegerField(
        help_text=_("Sequential index of this chunk within the resource"), default=0
    )

    # Metadata
    source_page = models.PositiveIntegerField(
        null=True, blank=True, help_text=_("Page number for PDF sources")
    )
    metadata = models.JSONField(
        default=dict, blank=True, help_text=_("Additional metadata about this chunk")
    )

    class Meta:
        unique_together = ["content_type", "object_id", "chunk_index"]
        indexes = [
            models.Index(fields=["content_type", "object_id"]),
            models.Index(fields=["weaviate_uuid"]),
        ]

    def __str__(self):
        return f"{self.resource} - Chunk {self.chunk_index}"

    @property
    def preview_text(self):
        """Return a preview of the chunk text"""
        return self.text[:100] + "..." if len(self.text) > 100 else self.text


class BotTemplate(BaseModel):
    """Predefined templates for creating bots with common configurations"""

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(
        help_text=_("Description of what this template is designed for")
    )
    system_prompt = models.TextField(
        help_text=_("Default system prompt for bots created from this template")
    )
    first_message = models.TextField(
        help_text=_("Default first message for bots created from this template")
    )
    default_language = models.CharField(
        max_length=5,
        choices=Bot.LANGUAGE_CHOICES,
        default="en",
        help_text=_("Default language for bots created from this template"),
    )
    response_style = models.CharField(
        max_length=50,
        choices=[
            ("FORMAL", "Formal"),
            ("CASUAL", "Casual"),
            ("FRIENDLY", "Friendly"),
            ("PROFESSIONAL", "Professional"),
            ("TECHNICAL", "Technical"),
        ],
        default="PROFESSIONAL",
        help_text=_("Default response style for bots created from this template"),
    )
    category = models.CharField(
        max_length=50,
        choices=[
            ("CUSTOMER_SUPPORT", "Customer Support"),
            ("SALES", "Sales Assistant"),
            ("HEALTHCARE", "Healthcare"),
            ("EDUCATION", "Education"),
            ("ECOMMERCE", "E-commerce"),
            ("GENERAL", "General Purpose"),
        ],
        default="GENERAL",
        help_text=_("Category this template belongs to"),
    )
    is_active = models.BooleanField(
        default=True, help_text=_("Whether this template is available for use")
    )

    class Meta:
        ordering = ["category", "name"]

    def __str__(self):
        return f"{self.name} ({self.get_category_display()})"
