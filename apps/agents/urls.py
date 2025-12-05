# apps/agent/urls.py

from django.urls import path

from apps.agents.views import CallsView, translate_to_turkish, call_callback

urlpatterns = [
    path("", CallsView.as_view(), name="calls"),
    path("translate/", translate_to_turkish, name="translate_to_turkish"),
    path("call-webhook/", call_callback, name="call_callback"),
]
