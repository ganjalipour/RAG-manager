# apps/platforms/urls.py

from django.urls import path

from . import views

urlpatterns = [
    path("", views.PlatformListView.as_view(), name="platform_instance_list"),
    path(
        "instances/create/",
        views.PlatformInstanceCreateView.as_view(),
        name="platform_instance_create",
    ),
    path(
        "instances/<int:pk>/edit/",
        views.PlatformInstanceUpdateView.as_view(),
        name="platform_instance_edit",
    ),
    path(
        "instances/<int:pk>/delete/",
        views.PlatformInstanceDeleteView.as_view(),
        name="platform_instance_delete",
    ),
    path(
        "instances/credentials/",
        views.PlatformCredentialsView.as_view(),
        name="platform_credentials",
    ),
]
