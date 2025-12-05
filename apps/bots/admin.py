# apps/bots/admin.py
from django.contrib import admin
from django.contrib.contenttypes.admin import GenericTabularInline

from .models import (
    Bot,
    BotFile,
    BotIntegration,
    BotTemplate,
    Chunk,
    FileResource,
    LinkResource,
    ResourceTag,
    ResourceTagAssignment,
    ResourceVersion,
)


class BotFileInline(admin.TabularInline):
    model = BotFile
    extra = 1


class BotIntegrationInline(admin.TabularInline):
    model = BotIntegration
    extra = 1


class ResourceTagAssignmentInline(GenericTabularInline):
    model = ResourceTagAssignment
    extra = 1


class ResourceVersionInline(GenericTabularInline):
    model = ResourceVersion
    extra = 0
    readonly_fields = (
        "version_number",
        "content_file",
        "changes",
        "created_by",
        "created_at",
    )
    can_delete = False
    max_num = 0


@admin.register(Bot)
class BotAdmin(admin.ModelAdmin):
    list_display = ("name", "created_by", "company", "created_at", "is_deleted")
    list_filter = ("created_by__company", "is_deleted")
    search_fields = ("name", "description", "created_by__username")
    inlines = [BotFileInline, BotIntegrationInline]


@admin.register(BotFile)
class BotFileAdmin(admin.ModelAdmin):
    list_display = ("bot", "file", "created_at", "is_deleted")
    list_filter = ("bot", "is_deleted")
    search_fields = ("bot__name", "file")


@admin.register(BotIntegration)
class BotIntegrationAdmin(admin.ModelAdmin):
    list_display = ("bot", "platform_instance", "is_active", "created_at", "is_deleted")
    list_filter = ("is_active", "is_deleted", "bot")
    search_fields = ("bot__name", "platform_instance__name")


@admin.register(FileResource)
class FileResourceAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "bot",
        "content_type",
        "file_type",
        "file_size",
        "is_active",
    )
    list_filter = ("content_type", "is_active", "bot")
    search_fields = ("name", "description", "bot__name")
    readonly_fields = ("file_size", "file_type")
    inlines = [ResourceTagAssignmentInline, ResourceVersionInline]


@admin.register(LinkResource)
class LinkResourceAdmin(admin.ModelAdmin):
    list_display = ("name", "bot", "url", "scrape_status", "last_synced", "is_active")
    list_filter = ("scrape_status", "is_active", "bot")
    search_fields = ("name", "description", "bot__name", "url")
    readonly_fields = ("last_synced", "last_checked", "http_status")
    inlines = [ResourceTagAssignmentInline, ResourceVersionInline]


@admin.register(ResourceTag)
class ResourceTagAdmin(admin.ModelAdmin):
    list_display = ("name", "created_at", "is_deleted")
    search_fields = ("name", "description")


@admin.register(BotTemplate)
class BotTemplateAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "category",
        "response_style",
        "default_language",
        "is_active",
        "created_at",
    )
    list_filter = ("category", "response_style", "default_language", "is_active")
    search_fields = ("name", "description", "system_prompt")
    readonly_fields = ("created_at", "updated_at")
    fieldsets = (
        (None, {"fields": ("name", "description", "category", "is_active")}),
        (
            "Bot Configuration",
            {
                "fields": (
                    "system_prompt",
                    "first_message",
                    "response_style",
                    "default_language",
                )
            },
        ),
        (
            "Metadata",
            {"fields": ("created_at", "updated_at"), "classes": ("collapse",)},
        ),
    )


@admin.register(Chunk)
class ChunkAdmin(admin.ModelAdmin):
    list_display = (
        "resource",
        "chunk_index",
        "weaviate_uuid",
        "preview_text",
        "source_page",
        "created_at",
    )
    list_filter = ("content_type", "source_page", "created_at")
    search_fields = ("text", "weaviate_uuid")
    readonly_fields = ("created_at", "updated_at", "weaviate_uuid")

    fieldsets = (
        (
            None,
            {
                "fields": (
                    "content_type",
                    "object_id",
                    "text",
                    "chunk_index",
                    "source_page",
                    "metadata",
                )
            },
        ),
        (
            "Weaviate Info",
            {"fields": ("weaviate_uuid",), "classes": ("collapse",)},
        ),
        (
            "Metadata",
            {"fields": ("created_at", "updated_at"), "classes": ("collapse",)},
        ),
    )

    def preview_text(self, obj):
        return obj.preview_text

    preview_text.short_description = "Preview"
