# apps/platforms/forms.py
import re

from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator

from .models import Platform, PlatformCredential, PlatformInstance


# forms.py
class PlatformInstanceForm(forms.ModelForm):
    class Meta:
        model = PlatformInstance
        fields = ["platform", "name"]
        widgets = {
            "platform": forms.Select(
                attrs={
                    "class": "mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500 sm:text-sm",
                    "hx-get": "/platforms/instances/credentials/",
                    "hx-target": "#credentials-container",
                    "hx-trigger": "change",
                    "hx-indicator": ".htmx-indicator",
                    "hx-include": "[name=platform]",
                }
            ),
            "name": forms.TextInput(
                attrs={
                    "class": "mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500 sm:text-sm",
                    "placeholder": "e.g., Sales WhatsApp, Support Telegram",
                }
            ),
        }
        error_messages = {
            "name": {
                "unique_together": "An instance with this name already exists for this platform. Please choose a different name.",
            }
        }

    def __init__(self, *args, company=None, **kwargs):
        self.company = company
        super().__init__(*args, **kwargs)

        if company:
            self.fields["platform"].queryset = Platform.objects.filter(is_active=True)

        if self.instance and self.instance.pk:
            self.fields["platform"].widget.attrs["disabled"] = True
            self.fields["platform"].required = False

        self.fields["name"].help_text = "A friendly name to identify this instance"
        self.fields["platform"].help_text = "Select the messaging platform to configure"

    def clean(self):
        cleaned_data = super().clean()
        platform = (
            cleaned_data.get("platform") or self.instance.platform
            if self.instance
            else None
        )
        name = cleaned_data.get("name")

        if not platform or not self.company:
            return cleaned_data

        # Check for duplicate name within the same company and platform
        name_exists = (
            PlatformInstance.objects.filter(
                company=self.company, platform=platform, name=name, is_active=True
            )
            .exclude(pk=self.instance.pk if self.instance else None)
            .exists()
        )

        if name_exists:
            self.add_error(
                "name",
                "An instance with this name already exists for this platform. Please choose a different name.",
            )

        # Get all credential values from the form data
        new_credentials = {}
        credential_errors = []

        for cred_def in platform.credential_definitions.all():
            # Skip required check for Web's auto-generated API key
            if platform.name.lower() == "web" and cred_def.key_name == "web_api_key":
                continue

            field_name = f"credential_{cred_def.id}"
            value = self.data.get(field_name)

            # Validate required credentials
            if cred_def.is_required and not value:
                credential_errors.append(f"{cred_def.key_name} is required")
                continue

            # Validate regex if specified
            if value and cred_def.validation_regex:
                try:
                    if not re.match(cred_def.validation_regex, value):
                        credential_errors.append(
                            f"Invalid format for {cred_def.key_name}"
                        )
                        continue
                except re.error:
                    pass  # Skip invalid regex patterns

            if value:
                new_credentials[cred_def.key_name] = value

        # Check for duplicate credentials
        if new_credentials:
            existing_instances = PlatformInstance.objects.filter(
                company=self.company, platform=platform, is_active=True
            ).exclude(pk=self.instance.pk if self.instance else None)

            for instance in existing_instances:
                existing_creds = {
                    cred.credential_definition.key_name: cred.value
                    for cred in instance.credentials.all()
                }

                matching_creds = []
                for key, new_value in new_credentials.items():
                    if key in existing_creds and existing_creds[key] == new_value:
                        matching_creds.append(key)

                if matching_creds and len(matching_creds) == len(new_credentials):
                    error_message = (
                        f"These credentials match an existing instance named '{instance.name}'. "
                        f"The following fields have identical values: {', '.join(matching_creds)}. "
                        "Please use different credentials or update the existing instance."
                    )
                    self.add_error("platform", error_message)
                    break

        if credential_errors:
            self.add_error("platform", " ".join(credential_errors))

        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.company = self.company  # Set company before saving

        if commit:
            instance.save()

        # Fetch existing credentials once
        existing_creds = {
            (cred.credential_definition_id): cred
            for cred in PlatformCredential.objects.filter(platform_instance=instance)
        }

        if instance.platform.name.lower() == "web":
            from apps.platforms.utils import generate_api_key

            cred_def = instance.platform.credential_definitions.filter(
                key_name="web_api_key"
            ).first()

            if cred_def and cred_def.id not in existing_creds:
                api_key = generate_api_key()
                PlatformCredential.objects.create(
                    platform_instance=instance,
                    credential_definition=cred_def,
                    value=api_key,
                )
        else:
            # Save or update manually entered credentials
            for cred_def in instance.platform.credential_definitions.all():
                field_name = f"credential_{cred_def.id}"
                value = self.data.get(field_name)

                if value:
                    if cred_def.id in existing_creds:
                        cred = existing_creds[cred_def.id]
                        cred.value = value
                        cred.save()
                    else:
                        PlatformCredential.objects.create(
                            platform_instance=instance,
                            credential_definition=cred_def,
                            value=value,
                        )

        return instance


class PlatformCredentialForm(forms.ModelForm):
    class Meta:
        model = PlatformCredential
        fields = ["value"]

    def __init__(
        self,
        *args,
        credential_definition=None,
        instance=None,
        platform_instance=None,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.credential_definition = credential_definition
        self.platform_instance = platform_instance

        if credential_definition:
            self.fields["value"].label = credential_definition.key_name
            self.fields["value"].help_text = credential_definition.description
            self.fields["value"].required = credential_definition.is_required

            # Determine widget based on whether it's a secret field
            widget_attrs = {
                "class": "mt-1 block w-full rounded-md border-gray-300 shadow-sm focus:border-blue-500 focus:ring-blue-500 sm:text-sm",
                "placeholder": f"Enter {credential_definition.key_name}",
            }

            self.fields["value"].widget = (
                forms.PasswordInput(attrs=widget_attrs)
                if credential_definition.is_secret
                else forms.TextInput(attrs=widget_attrs)
            )

            if credential_definition.validation_regex:
                self.fields["value"].validators.append(
                    RegexValidator(
                        regex=credential_definition.validation_regex,
                        message=f"Invalid format for {credential_definition.key_name}",
                    )
                )

    def clean_value(self):
        value = self.cleaned_data["value"]
        if (
            not value
            and self.credential_definition
            and self.credential_definition.is_required
        ):
            raise ValidationError(f"{self.credential_definition.key_name} is required")
        return value
