from django.urls import path

from . import views
from .views import chat_dashboard_view, generate_summary_view, webchat_api

urlpatterns = [
    path("", chat_dashboard_view, name="chat_dashboard"),
    path("<int:bot_id>/", chat_dashboard_view, name="chat_by_bot"),
    path(
        "<int:bot_id>/conversation/<int:conversation_id>/",
        chat_dashboard_view,
        name="chat_thread",
    ),
    path(
        "generate-summary/<int:conversation_id>/",
        generate_summary_view,
        name="generate_summary",
    ),
    path("chat/audio/", views.serve_audio, name="serve_audio"),
    path("api/webhook/", webchat_api, name="webchat_api"),
    path("chat/web/", views.web_chat_handler, name="web_chat_handler"),
]
