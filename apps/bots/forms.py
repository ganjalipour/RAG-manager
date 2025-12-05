import os

from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from ..platforms.models import PlatformInstance
from .config import BotTemplateFactory
from .models import Bot, BotIntegration, BotTemplate, FileResource, LinkResource


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True

    def __init__(self, attrs=None):
        default_attrs = {"multiple": True}
        if attrs:
            default_attrs.update(attrs)
        super().__init__(default_attrs)

    def value_from_datadict(self, data, files, name):
        if hasattr(files, "getlist"):
            return files.getlist(name)
        return files.get(name)


class BotForm(forms.ModelForm):
    template = forms.ModelChoiceField(
        queryset=BotTemplate.objects.filter(is_active=True),
        empty_label=_("Select a template (optional)"),
        required=False,
        widget=forms.Select(attrs={"class": "form-control", "id": "id_template"}),
        help_text=_(
            "Choose a template to automatically fill in fields, or leave blank to start from scratch"
        ),
    )

    additional_languages = forms.MultipleChoiceField(
        choices=Bot.LANGUAGE_CHOICES,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
        required=False,
        help_text=_("Select additional languages your agent should support"),
    )

    class Meta:
        model = Bot
        fields = [
            "template",
            "name",
            "company_name",
            "description",
            "default_language",
            "additional_languages",
            "system_prompt",
            "first_message",
        ]
        widgets = {
            "name": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": _("Enter a descriptive name for your agent"),
                }
            ),
            "company_name": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": _("Company name for this bot"),
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": _(
                        "Describe your AI agent's purpose and capabilities "
                        "(e.g., 'A customer support agent for a dental clinic that helps "
                        "patients schedule appointments, answers common questions about "
                        "services, and provides pre-visit instructions')"
                    ),
                }
            ),
            "default_language": forms.Select(
                attrs={
                    "class": "form-control",
                }
            ),
            "system_prompt": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 5,
                    "placeholder": _(
                        "Define your agent's personality and behavior. Example: "
                        "'You are a friendly and professional customer service representative "
                        "for ABC Dental Clinic. Always be empathetic, provide accurate information, "
                        "and guide users toward booking appointments when appropriate.'"
                    ),
                }
            ),
            "first_message": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 4,
                    "placeholder": _(
                        "Create a welcoming first message. Example: "
                        "'Hello! I'm your virtual assistant from ABC Dental Clinic. "
                        "I can help you schedule appointments, answer questions about our services, "
                        "and provide information about dental procedures. How can I assist you today?'"
                    ),
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)

        # Store the original instance if it exists
        self.original_instance = kwargs.get("instance", None)

        # Auto-populate company_name for new bots
        if not self.instance.pk and self.user and self.user.company:
            self.initial["company_name"] = self.user.company.name

        # Ensure default templates exist in database
        self._ensure_default_templates_exist()

    def clean_name(self):
        name = self.cleaned_data.get("name")
        company = self.user.company if self.user else None

        if not name or not company:
            return name

        # Check if a bot with this name already exists in the same company
        existing_bot = Bot.objects.filter(
            company=company, name__iexact=name  # case-insensitive comparison
        )

        # Exclude current instance when editing
        if self.instance and self.instance.pk:
            existing_bot = existing_bot.exclude(pk=self.instance.pk)

        if existing_bot.exists():
            raise forms.ValidationError(
                _(
                    "A bot with this name already exists in your company. Please choose a different name."
                )
            )

        return name

    def clean_additional_languages(self):
        additional_languages = self.cleaned_data.get("additional_languages", [])
        default_language = self.cleaned_data.get("default_language")

        # Remove default language from additional languages if present
        if default_language and default_language in additional_languages:
            additional_languages.remove(default_language)

        return additional_languages

    def clean(self):
        cleaned_data = super().clean()

        # Only validate user and company for new bot creation
        if not self.instance.pk:  # If this is a new bot
            if not self.user:
                raise forms.ValidationError("User is required to create a bot")

            if not getattr(self.user, "company", None):
                raise forms.ValidationError(
                    "User must belong to a company to create a bot"
                )

        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)

        # Only set created_by and company for new instances
        if not instance.pk:
            if self.user:
                instance.created_by = self.user
                instance.company = self.user.company

        # Handle additional_languages field
        additional_languages = self.cleaned_data.get("additional_languages", [])
        instance.additional_languages = additional_languages

        if commit:
            instance.save()
        return instance

    def _ensure_default_templates_exist(self):
        """Ensure default templates exist in database for form choices"""
        if not BotTemplate.objects.filter(is_active=True).exists():
            try:
                # Populate default templates if none exist
                result = BotTemplateFactory.populate_database_templates()
                if result["created"] > 0:
                    # Refresh the queryset for the template field
                    self.fields["template"].queryset = BotTemplate.objects.filter(
                        is_active=True
                    )
            except Exception:
                # If template creation fails, just continue without templates
                pass


class FileResourceForm(forms.ModelForm):
    ALLOWED_EXTENSIONS = [".pdf", ".txt", ".md", ".doc", ".docx"]
    ALLOWED_CONTENT_TYPES = {
        ".pdf": "application/pdf",
        ".txt": "text/plain",
        ".md": "text/markdown",
        ".doc": "application/msword",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }

    class Meta:
        model = FileResource
        fields = ["name", "description", "file", "content_type", "is_active"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control"}),
            "content_type": forms.Select(attrs={"class": "form-control"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def clean_file(self):
        file = self.cleaned_data.get("file")
        if file:
            ext = os.path.splitext(file.name)[1].lower()
            if ext not in self.ALLOWED_EXTENSIONS:
                raise ValidationError(
                    _("Unsupported file extension. Allowed types are %(types)s")
                    % {"types": ", ".join(self.ALLOWED_EXTENSIONS)}
                )

            # Check content type
            content_type = file.content_type
            if content_type not in self.ALLOWED_CONTENT_TYPES.values():
                raise ValidationError(_("Invalid file type."))

        return file


class MultipleFileResourceForm(forms.Form):
    ALLOWED_EXTENSIONS = [".pdf", ".txt", ".html", ".md", ".doc", ".docx"]

    files = forms.FileField(
        widget=MultipleFileInput(
            attrs={"class": "form-control", "accept": ",".join(ALLOWED_EXTENSIONS)}
        )
    )
    content_type = forms.ChoiceField(
        choices=FileResource._meta.get_field("content_type").choices,
        widget=forms.Select(attrs={"class": "form-control"}),
    )
    is_active = forms.BooleanField(
        initial=True,
        required=False,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )

    def clean_files(self):
        if not self.files:
            return []

        files = self.cleaned_data["files"]
        if not isinstance(files, (list, tuple)):
            files = [files]

        for file in files:
            ext = os.path.splitext(file.name)[1].lower()
            if ext not in self.ALLOWED_EXTENSIONS:
                raise ValidationError(
                    f"Unsupported file extension for {file.name}. "
                    f"Allowed types are {', '.join(self.ALLOWED_EXTENSIONS)}"
                )
        return files


class LinkResourceForm(forms.ModelForm):
    class Meta:
        model = LinkResource
        fields = ["name", "description", "url", "content_type", "is_active"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control"}),
            "url": forms.URLInput(attrs={"class": "form-control"}),
            "content_type": forms.Select(attrs={"class": "form-control"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def clean_url(self):
        url = self.cleaned_data.get("url")
        # Add any URL validation logic here
        return url


class BotIntegrationForm(forms.ModelForm):
    class Meta:
        model = BotIntegration
        fields = ["platform_instance", "is_active", "custom_config"]
        widgets = {
            "platform_instance": forms.Select(attrs={"class": "form-control"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "custom_config": forms.JSONField(
                widget=forms.Textarea(attrs={"class": "form-control"})
            ),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)

        if user and user.is_authenticated:
            self.fields["platform_instance"].queryset = PlatformInstance.objects.filter(
                company=user.company, is_active=True
            ).select_related("platform")

            # Customize the platform instance choices to show more info
            self.fields["platform_instance"].label_from_instance = (
                lambda obj: f"{obj.platform.name} - {obj.name}"
            )

    def clean(self):
        cleaned_data = super().clean()
        platform_instance = cleaned_data.get("platform_instance")

        if platform_instance:
            # Check if all required credentials are provided
            missing_credentials = (
                platform_instance.platform.credential_definitions.filter(
                    is_required=True
                ).exclude(
                    id__in=platform_instance.credentials.values_list(
                        "credential_definition_id", flat=True
                    )
                )
            )

            if missing_credentials.exists():
                raise ValidationError(
                    _(
                        "Cannot activate integration: Missing required credentials: %(creds)s"
                    )
                    % {
                        "creds": ", ".join(
                            missing_credentials.values_list("key_name", flat=True)
                        )
                    }
                )

        return cleaned_data


class BotDeleteForm(forms.Form):
    delete_conversations = forms.BooleanField(
        required=False,
        label="Also delete all conversations related to this bot?",
        initial=False,
    )


from django import forms

from .models import BotIntegration


class PlatformIntegrationForm(forms.ModelForm):
    class Meta:
        model = BotIntegration
        fields = ["platform_instance", "custom_config"]
        widgets = {
            "custom_config": forms.Textarea(attrs={"rows": 4}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user:
            self.fields["platform_instance"].queryset = PlatformInstance.objects.filter(
                company=user.company
            ).select_related("platform")
