# apps/platforms/admin.py
from django.contrib import admin
from django.utils.html import format_html

from .models import (
    Platform,
    PlatformCredential,
    PlatformCredentialDefinition,
    PlatformInstance,
)


class PlatformCredentialDefinitionInline(admin.TabularInline):
    model = PlatformCredentialDefinition
    extra = 1
    fields = ("key_name", "description", "is_required", "is_secret", "validation_regex")


class PlatformCredentialInline(admin.TabularInline):
    model = PlatformCredential
    extra = 1
    fields = ("credential_definition", "value")

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "credential_definition":
            if request._obj_ is not None:
                kwargs["queryset"] = PlatformCredentialDefinition.objects.filter(
                    platform=request._obj_.platform
                )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(Platform)
class PlatformAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "description_preview",
        "credential_count",
        "instance_count",
        "is_active",
    )
    list_filter = ("is_active", "created_at", "updated_at")
    search_fields = ("name", "description")
    inlines = [PlatformCredentialDefinitionInline]

    def description_preview(self, obj):
        if obj.description:
            return (
                obj.description[:100] + "..."
                if len(obj.description) > 100
                else obj.description
            )
        return "-"

    description_preview.short_description = "Description"

    def credential_count(self, obj):
        return obj.credential_definitions.count()

    credential_count.short_description = "Credentials"

    def instance_count(self, obj):
        return PlatformInstance.objects.filter(platform=obj).count()

    instance_count.short_description = "Active Instances"


@admin.register(PlatformCredentialDefinition)
class PlatformCredentialDefinitionAdmin(admin.ModelAdmin):
    list_display = (
        "key_name",
        "platform",
        "is_required",
        "is_secret",
        "has_validation",
    )
    list_filter = ("platform", "is_required", "is_secret", "created_at")
    search_fields = ("key_name", "platform__name", "description")
    readonly_fields = ("created_at", "updated_at")

    def has_validation(self, obj):
        return bool(obj.validation_regex)

    has_validation.boolean = True
    has_validation.short_description = "Has Validation"


@admin.register(PlatformInstance)
class PlatformInstanceAdmin(admin.ModelAdmin):
    list_display = ("name", "platform", "company", "credential_status", "is_active")
    list_filter = ("platform", "company", "is_active", "created_at")
    search_fields = ("name", "platform__name", "company__name")
    inlines = [PlatformCredentialInline]

    def get_form(self, request, obj=None, **kwargs):
        request._obj_ = obj
        return super().get_form(request, obj, **kwargs)

    def credential_status(self, obj):
        required_count = obj.platform.credential_definitions.filter(
            is_required=True
        ).count()
        provided_count = obj.credentials.count()

        if provided_count >= required_count:
            return format_html(
                '<span style="color: green;">✓ Complete ({}/{})</span>',
                provided_count,
                required_count,
            )
        return format_html(
            '<span style="color: red;">✗ Incomplete ({}/{})</span>',
            provided_count,
            required_count,
        )

    credential_status.short_description = "Credentials Status"


@admin.register(PlatformCredential)
class PlatformCredentialAdmin(admin.ModelAdmin):
    list_display = (
        "platform_instance",
        "credential_definition",
        "masked_value",
        "created_at",
    )
    list_filter = (
        "platform_instance__platform",
        "platform_instance__company",
        "credential_definition",
    )
    search_fields = (
        "platform_instance__name",
        "platform_instance__platform__name",
        "credential_definition__key_name",
    )
    readonly_fields = ("created_at", "updated_at")

    def masked_value(self, obj):
        if obj.credential_definition.is_secret:
            return "••••••••"
        return obj.value

    masked_value.short_description = "Value"

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if (
            db_field.name == "credential_definition"
            and request.resolver_match.kwargs.get("object_id")
        ):
            platform_instance = PlatformInstance.objects.get(
                pk=request.resolver_match.kwargs["object_id"]
            )
            kwargs["queryset"] = PlatformCredentialDefinition.objects.filter(
                platform=platform_instance.platform
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
