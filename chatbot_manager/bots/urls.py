from rest_framework.routers import DefaultRouter
from .views import BotViewSet
from django.urls import path
from . import views

router = DefaultRouter()
router.register(r'bots', BotViewSet, basename='bot')

urlpatterns = [
    path('', views.bot_list, name='bot-list'),
    path('create/', views.bot_create, name='bot-create'),
    path('<int:pk>/edit/', views.bot_edit, name='bot-edit'),
    path('file/<int:pk>/delete/', views.delete_file, name='file-delete'),
]