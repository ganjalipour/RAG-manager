# apps/bots/urls.py

from django.urls import path

from . import views

urlpatterns = [
    path("", views.BotListView.as_view(), name="bot_list"),
    path("create/", views.BotCreateView.as_view(), name="bot_create"),
    path("<int:pk>/edit/", views.BotUpdateView.as_view(), name="bot_edit"),
    path("<int:pk>/delete/", views.BotDeleteView.as_view(), name="bot_delete"),
    path(
        "file/<int:pk>/delete/", views.BotFileDeleteView.as_view(), name="file_delete"
    ),
    path(
        "link/<int:pk>/delete/",
        views.LinkResourceDeleteView.as_view(),
        name="link_delete",
    ),
    path("<int:pk>/upload/", views.BotFileUploadView.as_view(), name="file_upload"),
    path(
        "<int:pk>/integrate/",
        views.BotIntegrateView.as_view(),
        name="bot_integrate",
    ),
    path(
        "integrations/<int:pk>/delete/",
        views.PlatformIntegrationDeleteView.as_view(),
        name="integration_delete",
    ),
    path(
        "api/platform-instances/<int:pk>/credentials/",
        views.PlatformCredentialsView.as_view(),
        name="platform_credentials",
    ),
    # API endpoints
    path(
        "chatbot-response/",
        views.ChatbotResponseView.as_view(),
        name="chatbot_response",
    ),
    path("whatsapp/webhook", views.whatsapp_webhook, name="whatsapp-webhook"),
    path("instagram/webhook", views.instagram_webhook, name="instagram-webhook"),
    path(
        "bot/<int:bot_id>/save-whatsapp/",
        views.save_whatsapp_account_info,
        name="save-whatsapp-changes",
    ),
    path(
        "<int:bot_id>/integrations/add/",
        views.BotIntegrationAddView.as_view(),
        name="integration_add",
    ),
    path(
        "resource/<str:resource_type>/<int:resource_id>/toggle-active/",
        views.ResourceToggleActiveView.as_view(),
        name="resource_toggle_active",
    ),
    path(
        "<int:pk>/link-resource/add/",
        views.LinkResourceAddView.as_view(),
        name="link_resource_add",
    ),
    path(
        "api/config/",
        views.bot_config_api,
        name="bot_config_api",
    ),
    # Chunk management endpoints
    path(
        "resource/<str:resource_type>/<int:resource_id>/chunks/",
        views.ResourceChunksView.as_view(),
        name="resource_chunks",
    ),
    path(
        "chunk/<int:chunk_id>/update/",
        views.ChunkUpdateView.as_view(),
        name="chunk_update",
    ),
    path(
        "chunk/<int:chunk_id>/delete/",
        views.ChunkDeleteView.as_view(),
        name="chunk_delete",
    ),
    path("file/<int:file_id>/download/",
         views.FileDownloadView.as_view(),
         name="file_download"),
]
