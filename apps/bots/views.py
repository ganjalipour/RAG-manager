# apps/bots/views.py
import json
import mimetypes

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_page
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.views.generic import DeleteView, ListView, UpdateView, View
from django.views.generic.edit import CreateView
from google.cloud import storage

from config import settings
from llm_toolkit import LLMFactory
from llm_toolkit.conversational_models import BotConversation
from logger import LOG
from rag_flow.config import EmbeddingConfig
from rag_flow.embedding_manager import EmbeddingManager
from utils import get_conf
from ..agents.models import Call

from ..chat.models import ChatHistory, Conversation, Message
from ..chat.utils import (
    get_or_create_conversation,
    handle_audio_message,
    handle_image_message,
)
from ..platforms.models import PlatformCredential, PlatformInstance
from ..platforms.utils import get_example_curl
from .forms import (
    BotDeleteForm,
    BotForm,
    FileResourceForm,
    LinkResourceForm,
    PlatformIntegrationForm,
)
from .integration_utils import (
    extract_user_and_business_data,
    send,
    send_instagram_message,
    send_typing_indicator,
)
from .models import (
    Bot,
    BotIntegration,
    Chunk,
    FileResource,
    LinkResource,
    ResourceTagAssignment,
)
from .utils import get_bot_file_path, process_uploaded_files, generate_signed_gcs_url

openai_chat_model = LLMFactory.create_model().get_model(top_p=float(get_conf("TOP_P")))


class BotListView(LoginRequiredMixin, ListView):
    model = Bot
    template_name = "bots/bot_list.html"
    context_object_name = "bots"

    def get_queryset(self):
        return (
            Bot.objects.filter(created_by=self.request.user)
            .annotate(
                file_resource_count=Count("file_resources"),
                link_resource_count=Count("link_resources"),
                total_resource_count=Count("file_resources") + Count("link_resources"),
                active_integrations=Count(
                    "integrations", filter=Q(integrations__is_active=True)
                ),
            )
            .select_related("created_by", "company")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        return context


class BotCreateView(LoginRequiredMixin, CreateView):
    model = Bot
    form_class = BotForm
    template_name = "bots/bot_create.html"
    success_url = reverse_lazy("bot_list")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        messages.success(
            self.request, f'Bot "{form.instance.name}" was created successfully!'
        )
        return response


class BotUpdateView(LoginRequiredMixin, UpdateView):
    model = Bot
    form_class = BotForm
    template_name = "bots/bot_edit.html"

    def get_queryset(self):
        return Bot.objects.filter(created_by=self.request.user)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        all_instances = PlatformInstance.objects.filter(
            company=self.request.user.company, is_active=True
        ).select_related("platform")
        used_instances = PlatformInstance.objects.filter(
            botintegration__isnull=False, company=self.request.user.company
        )
        available_platform_instances = all_instances.exclude(
            id__in=used_instances.values_list("id", flat=True)
        )
        context.update(
            {
                "file_form": FileResourceForm(),
                "link_form": LinkResourceForm(),
                "available_platform_instances": available_platform_instances,
                "integrations": self.object.integrations.select_related(
                    "platform_instance__platform"
                ).prefetch_related("platform_instance__credentials"),
                "resource_tags": ResourceTagAssignment.objects.filter(
                    Q(
                        content_type__model="fileresource",
                        object_id__in=FileResource.objects.filter(
                            bot=self.object
                        ).values_list("id", flat=True),
                    )
                    | Q(
                        content_type__model="linkresource",
                        object_id__in=LinkResource.objects.filter(
                            bot=self.object
                        ).values_list("id", flat=True),
                    )
                ).select_related("tag"),
                "resources": sorted(
                    list(FileResource.objects.filter(bot=self.object))
                    + list(LinkResource.objects.filter(bot=self.object)),
                    key=lambda x: x.created_at,
                    reverse=True,
                ),
            }
        )
        # If this bot is integrated with the Web platform, grab its API key
        web_key = None
        curl_example = None
        for integration in self.object.integrations.select_related(
                "platform_instance__platform"
        ).all():
            inst = integration.platform_instance
            if inst.platform.name.lower() == "web":
                # assume only one "api_key" credential per web instance
                cred = inst.credentials.filter(
                    credential_definition__key_name="web_api_key"
                ).first()

                if cred:
                    web_key = cred.value
                    curl_example = get_example_curl(self.object, inst, self.request)
                break

        context["web_api_key"] = web_key
        context["curl_example"] = curl_example

        return context

    def get_success_url(self):
        return reverse_lazy("bot_edit", kwargs={"pk": self.object.pk})

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request, f'Bot "{form.instance.name}" was updated successfully!'
        )
        return response


class BotDeleteView(LoginRequiredMixin, DeleteView):
    model = Bot
    success_url = reverse_lazy("bot_list")
    template_name = "bots/bot_confirm_delete.html"

    def get_queryset(self):
        return Bot.objects.filter(created_by=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["form"] = kwargs.get("form") or BotDeleteForm()
        return context

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        form = BotDeleteForm(request.POST)

        if form.is_valid():
            if form.cleaned_data["delete_conversations"]:
                # Delete all related conversations
                Conversation.objects.filter(bot=self.object).delete()
            else:
                # Preserve conversations and mark them
                Conversation.objects.filter(bot=self.object).update(
                    deleted_bot_name=self.object.name, bot=None
                )

            # Delete the bot's Weaviate collection and all embeddings
            bot_id = self.object.id
            try:
                embedding_config = EmbeddingConfig.load_from_env()
                embedding_config.collection_name = f"Bot_{bot_id}"
                embedding_manager = EmbeddingManager(config=embedding_config)

                # Delete the entire collection
                result = embedding_manager.delete_collection()
                if not result["success"]:
                    LOG.error(f"Failed to delete collection: {result['message']}")
                    messages.warning(
                        request,
                        f'Bot deleted but there was an issue cleaning up embeddings: {result["message"]}',
                    )

            except Exception as e:
                LOG.error(f"Error deleting Weaviate collection for bot {bot_id}: {e}")
                messages.warning(
                    request,
                    f"Bot deleted but there was an issue cleaning up embeddings: {e}",
                )

            self.object.delete()
            messages.success(
                request, f'Bot "{self.object.name}" was deleted successfully.'
            )
            return HttpResponseRedirect(self.success_url)

        # If form invalid (unlikely), show again
        return self.render_to_response(self.get_context_data(form=form))


class ResourceDeleteView(LoginRequiredMixin, DeleteView):
    def get_queryset(self):
        return self.model.objects.filter(bot__created_by=self.request.user)

    def get_success_url(self):
        return reverse_lazy("bot_edit", kwargs={"pk": self.object.bot.pk})


class FileResourceDeleteView(ResourceDeleteView):
    model = FileResource


class LinkResourceAddView(LoginRequiredMixin, View):
    def post(self, request, pk):
        try:
            bot = get_object_or_404(Bot, pk=pk, created_by=request.user)
            data = json.loads(request.body)
            form = LinkResourceForm(data)
            if form.is_valid():
                resource = form.save(commit=False)
                resource.bot = bot
                resource.save()
                return JsonResponse(
                    {
                        "status": "success",
                        "message": "Link resource added successfully!",
                        "resource": {
                            "id": resource.id,
                            "name": resource.name,
                            "url": resource.url,
                            "content_type": resource.content_type,
                        },
                    }
                )
            return JsonResponse(
                {
                    "status": "error",
                    "errors": {"message": "Validation failed", "details": form.errors},
                }
            )
        except Exception as e:
            return JsonResponse(
                {"status": "error", "errors": {"message": str(e)}}, status=500
            )


class LinkResourceDeleteView(ResourceDeleteView):
    model = LinkResource

    def get_success_url(self):
        messages.success(self.request, "Link resource was deleted successfully!")
        return reverse_lazy("bot_edit", kwargs={"pk": self.object.bot.pk})

    def post(self, request, *args, **kwargs):
        try:
            return super().post(request, *args, **kwargs)
        except Exception as e:
            messages.error(request, f"Failed to delete link resource: {str(e)}")
            return HttpResponseRedirect(self.get_success_url())


class PlatformIntegrationDeleteView(LoginRequiredMixin, DeleteView):
    model = BotIntegration

    def get_queryset(self):
        return super().get_queryset().filter(bot__created_by=self.request.user)

    def get_success_url(self):
        messages.success(self.request, "Integration was removed successfully.")
        return reverse_lazy("bot_edit", kwargs={"pk": self.object.bot.pk})

    def post(self, request, *args, **kwargs):
        try:
            return super().post(request, *args, **kwargs)
        except Exception as e:
            messages.error(request, f"Failed to remove integration: {str(e)}")
            return HttpResponseRedirect(self.get_success_url())


class ChatbotResponseView(LoginRequiredMixin, View):
    def post(self, request, *args, **kwargs):
        try:
            data = json.loads(request.body)
            user_message = data.get("message", "")
            bot_id = data.get("bot_id")
            recipient_number = data.get("recipient_number", "-1")
            LOG.debug(f"{recipient_number=}")
            bot = get_object_or_404(Bot, id=bot_id, created_by=request.user)
            history = ChatHistory.objects.filter(
                bot=bot, recipient_number=recipient_number
            ).order_by("-created_at")[:5]
            context = [
                {"user": chat.user_message, "assistant": chat.bot_response}
                for chat in reversed(history)
            ]
            chatbot = BotConversation(
                chat_model=openai_chat_model,
                bot_id=bot_id,
                history=context,
                language="tr",
            )
            response = chatbot.get_answer(user_message)
            ChatHistory.objects.create(
                bot=bot,
                user_message=user_message,
                bot_response=response,
                recipient_number=recipient_number,
            )
            platform = (
                bot.integrations.first().platform_instance.platform
                if bot.integrations.exists()
                else None
            )
            if recipient_number and platform:
                conversation = get_or_create_conversation(
                    bot, recipient_number, platform
                )
                Message.objects.create(
                    conversation=conversation, content=user_message, is_bot=False
                )
                Message.objects.create(
                    conversation=conversation, content=response, is_bot=True
                )
            return JsonResponse({"response": response})
        except Bot.DoesNotExist:
            return JsonResponse({"error": "Bot not found"}, status=404)
        except Exception as e:
            return JsonResponse({"error": str(e)}, status=500)

    def get(self, request, *args, **kwargs):
        return JsonResponse({"error": "Method not allowed"}, status=405)


class BotFileDeleteView(LoginRequiredMixin, DeleteView):
    """Legacy view for deleting bot files - maintained for backward compatibility"""

    model = FileResource

    def get_queryset(self):
        return FileResource.objects.filter(bot__created_by=self.request.user)

    def get_success_url(self):
        return reverse_lazy("bot_edit", kwargs={"pk": self.object.bot.pk})

    def delete_from_storage(self, file_obj):
        try:
            if settings.PROJECT_ENV == "prod":
                file_obj.storage.delete(file_obj.name)
            else:
                file_obj.delete()
        except Exception as e:
            messages.error(self.request, f"Error deleting file from storage: {str(e)}")
            return False
        return True

    def post(self, request, *args, **kwargs):
        self.object = self.get_object()
        success_url = self.get_success_url()

        try:
            # Delete the actual file
            if self.object.file:
                self.delete_from_storage(self.object.file)

            bot_id = self.object.bot.id
            source = self.object.name

            # Delete the database record
            self.object.delete()

            embedding_config = EmbeddingConfig.load_from_env()
            embedding_config.collection_name = f"Bot_{bot_id}"
            EmbeddingManager(config=embedding_config).delete_objects_by_source(source)

            messages.success(request, "File was deleted successfully!")
        except Exception as e:
            messages.error(request, f"Error deleting file: {str(e)}")
            return redirect(success_url)

        return redirect(success_url)


class BotFileUploadView(LoginRequiredMixin, View):
    def __init__(self):
        super().__init__()
        if settings.PROJECT_ENV == "prod":
            self.storage_client = storage.Client.from_service_account_json(
                settings.GOOGLE_APPLICATION_CREDENTIALS
            )
            self.bucket = self.storage_client.bucket(
                settings.GCLOUD_STORAGE_BUCKET or "chatbots_files"
            )

    def process_for_embeddings(self, file, bot_id, resource):
        """Process the file for embeddings"""
        # Create a copy of the file for processing
        file.seek(0)
        try:
            process_uploaded_files([file], bot_id, resource)
            LOG.info(f"Successfully processed {file.name}")
            return True, "success"
        except Exception as e:
            LOG.error(f"Failed to generate embeddings for file {file.name}: {str(e)}")
            return False, str(e)

    def post(self, request, pk):
        try:
            bot = get_object_or_404(Bot, pk=pk, created_by=request.user)

            uploaded_files = request.FILES.getlist("files")
            if not uploaded_files:
                return JsonResponse(
                    {
                        "status": "error",
                        "errors": {"message": "No files were uploaded."},
                    },
                    status=400,
                )

            # Check for duplicate filenames
            existing_files = FileResource.objects.filter(
                bot=bot, is_active=True
            ).values_list("original_filename", flat=True)

            duplicate_files = []
            for uploaded_file in uploaded_files:
                if uploaded_file.name in existing_files:
                    duplicate_files.append(uploaded_file.name)

            if duplicate_files:
                return JsonResponse(
                    {
                        "status": "error",
                        "error_type": "duplicate_files",
                        "message": "Files with the same names already exist. Please rename before uploading.",
                        "duplicate_files": duplicate_files,
                    },
                    status=409,
                )

            results = []

            for uploaded_file in uploaded_files:
                file_size = uploaded_file.size
                file_content = uploaded_file.read()
                uploaded_file.seek(0)

                file_ext = uploaded_file.name.split(".")[-1].lower()
                content_type_mapping = {
                    "pdf": "PDF",
                    "txt": "TEXT",
                    "html": "HTML",
                    "md": "MARKDOWN",
                    "doc": "TEXT",
                    "docx": "TEXT",
                }
                content_type = content_type_mapping.get(file_ext, "TEXT")

                form_data = {
                    "name": uploaded_file.name,
                    "description": "",
                    "content_type": content_type,
                    "is_active": True,
                }

                form = FileResourceForm(form_data, {"file": uploaded_file})

                if form.is_valid():
                    with transaction.atomic():
                        resource = form.save(commit=False)
                        resource.bot = bot
                        resource.original_filename = uploaded_file.name
                        resource.file_size = file_size
                        resource.file_type = (
                                mimetypes.guess_type(uploaded_file.name)[0]
                                or "application/octet-stream"
                        )
                        file_path = get_bot_file_path(bot.id, uploaded_file.name)
                        from django.core.files.base import ContentFile

                        content_file = ContentFile(file_content)
                        content_file.name = uploaded_file.name
                        content_file.content_type = uploaded_file.content_type
                        resource.file.save(file_path, content_file, save=False)

                        if settings.PROJECT_ENV == "prod":
                            resource.storage_url = f"https://storage.googleapis.com/{settings.GCLOUD_STORAGE_BUCKET}/{file_path}"

                        resource.save()

                        success, result = self.process_for_embeddings(
                            uploaded_file, bot.id, resource
                        )
                        if not success:
                            if resource.file:
                                resource.file.delete()
                            resource.delete()
                            results.append(
                                {
                                    "name": uploaded_file.name,
                                    "status": "error",
                                    "error": f"Embedding failed: {result}",
                                }
                            )
                            continue

                        results.append(
                            {
                                "name": resource.name,
                                "status": "success",
                                "url": (
                                    resource.storage_url
                                    if hasattr(resource, "storage_url")
                                    else resource.file.url
                                ),
                                "content_type": resource.file_type,
                                "size": file_size,
                            }
                        )
                else:
                    results.append(
                        {
                            "name": uploaded_file.name,
                            "status": "error",
                            "error": form.errors,
                        }
                    )
            return JsonResponse({"status": "success", "files": results})

        except Exception as e:
            LOG.error(f"Error during file upload: {str(e)}")
            return JsonResponse(
                {"status": "error", "errors": {"message": str(e)}}, status=500
            )


class BotIntegrateView(LoginRequiredMixin, UpdateView):
    """Handle bot integration - kept for backward compatibility"""

    model = Bot
    form_class = PlatformIntegrationForm
    template_name = "bots/bot_integration.html"

    def get_queryset(self):
        return Bot.objects.filter(created_by=self.request.user)

    def form_valid(self, form):
        integration = form.save(commit=False)
        integration.bot = self.get_object()

        # Handle platform credentials
        platform_instance = form.cleaned_data["platform_instance"]
        integration.platform_instance = platform_instance
        integration.save()

        # Save credentials
        for credential in platform_instance.platform.credential_definitions.all():
            value = form.cleaned_data.get(f"credential_{credential.id}")
            if value:
                PlatformCredential.objects.create(
                    platform_instance=platform_instance,
                    credential_definition=credential,
                    value=value,
                )

        messages.success(self.request, "Integration settings updated successfully!")
        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy("bot_edit", kwargs={"pk": self.object.pk})


class PlatformCredentialsView(LoginRequiredMixin, View):
    """API endpoint to get credential definitions for a platform instance"""

    def get(self, request, pk):
        try:
            platform_instance = get_object_or_404(
                PlatformInstance, pk=pk, company=request.user.company
            )

            credentials = platform_instance.platform.credential_definitions.all()
            credential_data = [
                {
                    "id": cred.id,
                    "key_name": cred.key_name,
                    "description": cred.description,
                    "is_required": cred.is_required,
                    "is_secret": cred.is_secret,
                    "validation_regex": cred.validation_regex,
                }
                for cred in credentials
            ]

            return JsonResponse(credential_data, safe=False)

        except PlatformInstance.DoesNotExist:
            return JsonResponse({"error": "Platform instance not found"}, status=404)
        except Exception as e:
            return JsonResponse({"error": str(e)}, status=500)


class BotIntegrationAddView(LoginRequiredMixin, CreateView):
    model = BotIntegration
    fields = ["platform_instance"]
    http_method_names = ["post"]

    def dispatch(self, request, *args, **kwargs):
        self.bot = get_object_or_404(
            Bot, id=self.kwargs["bot_id"], created_by=request.user
        )
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        form.instance.bot = self.bot
        response = super().form_valid(form)
        messages.success(self.request, "Integration added successfully.")
        return response

    def get_success_url(self):
        return reverse("bot_edit", kwargs={"pk": self.bot.id}) + "#integrations"

    def form_invalid(self, form):
        messages.error(self.request, "Failed to add integration. Please try again.")
        return HttpResponseRedirect(self.get_success_url())


class FileDownloadView(LoginRequiredMixin, View):
    def get(self, request, file_id):
        file = get_object_or_404(FileResource, id=file_id, bot__created_by=request.user)

        if settings.PROJECT_ENV == "prod":
            # Use GCS signed URL
            blob_name = file.file.name  # path like bot_files/...
            signed_url = generate_signed_gcs_url(blob_name)
            return redirect(signed_url)
        else:
            # Local file download
            return redirect(file.file.url)


@method_decorator(require_http_methods(["POST"]), name="dispatch")
class ResourceToggleActiveView(LoginRequiredMixin, View):
    def post(self, request, resource_id, resource_type):
        try:
            # Choose model based on resource type
            if resource_type == "file":
                model = FileResource
            elif resource_type == "link":
                model = LinkResource
            else:
                return JsonResponse(
                    {"status": "error", "message": "Invalid resource type"}, status=400
                )

            # Get the resource
            resource = get_object_or_404(
                model, id=resource_id, bot__created_by=request.user
            )

            # Update the status
            data = json.loads(request.body)
            new_active_status = data.get("is_active", False)
            resource.is_active = new_active_status
            resource.save()

            if resource_type == "file":
                # Update embeddings metadata
                try:
                    # Update the embeddings metadata
                    embedding_config = EmbeddingConfig.load_from_env()
                    embedding_config.collection_name = f"Bot_{resource.bot.id}"
                    EmbeddingManager(
                        config=embedding_config
                    ).update_active_status_by_source(
                        resource.original_filename, new_active_status
                    )

                    LOG.info(f"Updated embeddings for resource {resource_id}")

                except Exception as e:
                    LOG.exception(
                        f"Error updating embeddings metadata for resource {resource_id}: {e}"
                    )
                    # Continue with the response even if embedding update fails
                    pass

            return JsonResponse({"status": "success", "is_active": resource.is_active})

        except (FileResource.DoesNotExist, LinkResource.DoesNotExist):
            return JsonResponse(
                {"status": "error", "message": "Resource not found"}, status=404
            )
        except Exception as e:
            return JsonResponse({"status": "error", "message": str(e)}, status=500)


def get_bot_response(prompt: str, bot_id, phone_number):
    try:
        # Fetch the bot instance
        bot = Bot.objects.get(id=bot_id)

        # Retrieve the last 10 chat history entries based on 'updated_at'
        history = ChatHistory.objects.filter(bot=bot).order_by("-created_at")[:10]

        # Prepare conversation context from history
        context = [
            {"user": chat.user_message, "assistant": chat.bot_response}
            for chat in reversed(history)
        ]
        chatbot = BotConversation(
            chat_model=openai_chat_model,
            bot_id=bot_id,
            history=context,
            language="tr",
        )
        response_ = chatbot.get_answer(prompt)

        ChatHistory.objects.create(
            bot=bot,
            user_message=prompt,
            bot_response=response_,
            recipient_number=phone_number,
            is_deleted=False,
        )
        # platform = (
        #     bot.integrations.first().platform_instance.platform
        #     if bot.integrations.exists()
        #     else None
        # )
        # if phone_number and platform:
        #     conversation = get_or_create_conversation(bot, phone_number, platform)
        #
        #     Message.objects.create(
        #         conversation=conversation, content=prompt, is_bot=False
        #     )
        #
        #     Message.objects.create(
        #         conversation=conversation, content=response_, is_bot=True
        #     )
        return response_

    except Bot.DoesNotExist:
        return "Error: Bot not found."
    except Exception as e:
        return f"Error: {str(e)}"


def save_whatsapp_account_info(request, bot_id):
    if request.method == "POST":
        access_token = request.POST.get("access_token")
        phone_number_id = request.POST.get("phone_number_id")

        try:
            bot = Bot.objects.get(id=bot_id)
            bot.access_token = access_token
            bot.phone_num_id = phone_number_id
            bot.save()
            LOG.info(f"WhatsApp settings saved successfully! - {request=}")
        except Bot.DoesNotExist:
            LOG.exception(f"Bot not found! - {request=}")

        return HttpResponse({"success": "true"})


@csrf_exempt
def whatsapp_webhook(request):
    """Handles messages coming from WhatsApp (text and audio)."""
    if request.method == "GET":
        VERIFY_TOKEN = "1234"
        mode = request.GET.get("hub.mode")
        token = request.GET.get("hub.verify_token")
        challenge = request.GET.get("hub.challenge")

        if mode == "subscribe" and token == VERIFY_TOKEN:
            return HttpResponse(challenge, status=200)
        return HttpResponse("error", status=403)

    if request.method == "POST":
        data = json.loads(request.body)
        LOG.info(f"{data = }")

        if "messages" not in data["entry"][0]["changes"][0]["value"]:
            LOG.info("Ignoring non-message update")
            return JsonResponse({"status": "ignored"})

        phone_number, profile_name, business_number_id, message_data = (
            extract_user_and_business_data(data)
        )

        # Get bot ID
        platform_cred = PlatformCredential.objects.filter(
            credential_definition_id=2, value=business_number_id
        ).first()
        platform_instance = platform_cred.platform_instance.id
        bot_id = (
            BotIntegration.objects.filter(platform_instance_id=platform_instance)
            .first()
            .bot.id
        )

        api_key = PlatformCredential.objects.filter(
            credential_definition_id=1, platform_instance_id=platform_instance
        ).first()

        # Show the user on whatsapp the bot is typing
        message_id = message_data.get("id")
        send_typing_indicator(
            phone_number_id=business_number_id,
            access_token=api_key.value,
            message_id=message_id,
        )

        message_type = message_data.get("type")
        message_text = ""
        audio_url = None

        if message_type == "text":
            message_text = message_data["text"]["body"]

        elif message_type == "audio":
            message_text, audio_url = handle_audio_message(
                message_data, api_key.value, phone_number
            )

        elif message_type == "image":
            message_text, image_url = handle_image_message(
                message_data, api_key.value, phone_number
            )

        else:
            LOG.info(f"Ignoring unsupported message type: {message_type}")
            return JsonResponse({"status": "unsupported"}, status=200)

        # Generate response
        if message_type == "image":
            bot_response = message_text  # Already handled by OpenAI Vision
        else:
            bot_response = get_bot_response(message_text, bot_id, phone_number)

        # Send bot reply
        send(
            recipient_phone_number=phone_number,
            profile_name=profile_name,
            access_token=api_key.value,
            business_number_id=business_number_id,
            message=bot_response,
        )

        # Save to DB
        bot = Bot.objects.get(id=bot_id)
        platform = (
            bot.integrations.first().platform_instance.platform
            if bot.integrations.exists()
            else None
        )
        if phone_number and platform:
            conversation = get_or_create_conversation(bot, phone_number, platform)

            # Save user message
            Message.objects.create(
                conversation=conversation,
                content=message_text,
                is_bot=False,
                message_type=(
                    "voice"
                    if message_type == "audio"
                    else "image" if message_type == "image" else "text"
                ),
                audio_url=audio_url if message_type == "audio" else None,
                image_url=image_url if message_type == "image" else None,
                transcription=message_text if message_type == "audio" else None,
            )

            # Save bot reply
            Message.objects.create(
                conversation=conversation,
                content=bot_response,
                is_bot=True,
                message_type="text",
            )

        return JsonResponse({"status": "success"})

    return JsonResponse({"error": "Method not allowed"}, status=405)


@csrf_exempt
def instagram_webhook(request):
    if request.method == "GET":
        VERIFY_TOKEN = "1234"
        mode = request.GET.get("hub.mode")
        token = request.GET.get("hub.verify_token")
        challenge = request.GET.get("hub.challenge")

        if mode == "subscribe" and token == VERIFY_TOKEN:
            return HttpResponse(challenge, status=200)
        return HttpResponse("error", status=403)

    if request.method == "POST":
        try:
            data = json.loads(request.body)
            LOG.info(f"Instagram Webhook Data:{data}")
            for entry in data.get("entry", []):
                messaging_events = entry.get("messaging", [])
                for event in messaging_events:
                    sender_id = event.get("sender", {}).get("id")
                    recipient_id = event.get("recipient", {}).get("id")
                    message = event.get("message", {})

                    # Skip echo messages (messages sent by the bot itself)
                    if message.get("is_echo"):
                        LOG.info("Skipping echo message")
                        continue

                    # Ensure message contains text
                    user_text = message.get("text")
                    if not sender_id or not user_text:
                        LOG.info("No sender or text. Ignoring.")
                        continue

                    # Find Platform Instance for this Instagram Business ID
                    business_id = recipient_id
                    platform_instance_cred = (
                        PlatformCredential.objects.filter(
                            credential_definition__key_name="instagram_business_id",
                            value=business_id,
                        )
                        .select_related("platform_instance")
                        .first()
                    )

                    if not platform_instance_cred:
                        LOG.warning(
                            "No matching platform instance for Instagram business ID"
                        )
                        continue

                    platform_instance = platform_instance_cred.platform_instance

                    # Find bot linked to this platform instance
                    integration = BotIntegration.objects.filter(
                        platform_instance=platform_instance
                    ).first()
                    if not integration:
                        LOG.warning("No bot linked to this Instagram platform instance")
                        continue

                    bot = integration.bot

                    # Generate bot reply
                    bot_response = get_bot_response(user_text, bot.id, sender_id)

                    # Save conversation and messages
                    conversation = get_or_create_conversation(
                        bot, sender_id, platform_instance.platform
                    )

                    Message.objects.create(
                        conversation=conversation,
                        content=user_text,
                        is_bot=False,
                        message_type="text",
                    )

                    Message.objects.create(
                        conversation=conversation,
                        content=bot_response,
                        is_bot=True,
                        message_type="text",
                    )

                    # Send reply back to Instagram
                    access_token = (
                        PlatformCredential.objects.filter(
                            platform_instance=platform_instance,
                            credential_definition__key_name="access_token",
                        )
                        .values_list("value", flat=True)
                        .first()
                    )

                    if not access_token:
                        LOG.warning(
                            "No access_token credential found for Instagram platform instance"
                        )
                        continue

                    send_instagram_message(
                        user_psid=sender_id,
                        reply_text=bot_response,
                        access_token=access_token,
                        instagram_business_account_id=business_id,
                    )

            return JsonResponse({"status": "received"}, status=200)

        except Exception as e:
            LOG.error(f"Instagram Webhook Error: {str(e)}")
            return JsonResponse({"error": str(e)}, status=500)

    return JsonResponse({"error": "Method not allowed"}, status=405)


@csrf_exempt
@cache_page(60 * 5)  # Cache for 5 minutes
def bot_config_api(request):
    """
    API endpoint to get bot configuration (system prompt, description, first message)

    Request: POST /bots/api/config/
    Headers: Content-Type: application/json
    Body: {
        "bot_id": 123,
        "auth_key": "your-web-api-key"
    }

    Response: {
        "status": "success",
        "bot": {
            "id": 123,
            "name": "Bot Name",
            "company_name": "Company Name",
            "description": "Bot description...",
            "system_prompt": "You are a helpful assistant...",
            "first_message": "Hello! How can I help you?",
            "default_language": "en",
            "additional_languages": ["tr", "ar"],
            "created_at": "2023-01-01T00:00:00Z",
            "updated_at": "2023-01-01T00:00:00Z"
        }
    }
    """
    if request.method != "POST":
        return JsonResponse(
            {"status": "error", "message": "Only POST method allowed"}, status=405
        )

    try:
        # Parse request data
        data = json.loads(request.body)
        bot_id = data.get("bot_id")
        auth_key = data.get("auth_key")

        # Validate required fields
        if not bot_id or not auth_key:
            return JsonResponse(
                {"status": "error", "message": "Both bot_id and auth_key are required"},
                status=400,
            )

        if auth_key != get_conf("ADMIN_KEY"):
            return JsonResponse(
                {"status": "error", "message": "Unauthorized Access"}, status=401
            )

        # Get the bot
        try:
            bot = Bot.objects.get(id=bot_id)
        except Bot.DoesNotExist:
            return JsonResponse(
                {"status": "error", "message": "Bot not found"}, status=404
            )
        call = Call.objects.filter(bot_id=bot_id).last()
        call_id = call.id if call else None

        return JsonResponse(
            {
                "status": "success",
                "bot": {
                    "id": bot.id,
                    "name": bot.name,
                    "call_id": call_id,
                    "company_name": bot.company_name,
                    "description": bot.description,
                    "system_prompt": bot.system_prompt,
                    "first_message": bot.first_message,
                    "default_language": bot.default_language,
                    "additional_languages": bot.additional_languages,
                    "created_at": bot.created_at.isoformat(),
                    "updated_at": bot.updated_at.isoformat(),
                },
            }
        )

    except json.JSONDecodeError:
        return JsonResponse(
            {"status": "error", "message": "Invalid JSON in request body"}, status=400
        )
    except Exception as e:
        LOG.error(f"Error in bot_config_api: {e}")
        return JsonResponse(
            {"status": "error", "message": "Internal server error"}, status=500
        )


# Chunk Management Views


class ResourceChunksView(LoginRequiredMixin, View):
    """View to list all chunks for a specific resource"""

    def get(self, request, resource_id, resource_type):
        try:
            # Get the resource model
            if resource_type == "file":
                model = FileResource
            elif resource_type == "link":
                model = LinkResource
            else:
                return JsonResponse(
                    {"status": "error", "message": "Invalid resource type"}, status=400
                )

            # Get the resource
            resource = get_object_or_404(
                model, id=resource_id, bot__company=request.user.company
            )

            # Get content type for the resource
            from django.contrib.contenttypes.models import ContentType

            content_type = ContentType.objects.get_for_model(resource)

            # Get all chunks for this resource
            chunks = Chunk.objects.filter(
                content_type=content_type, object_id=resource.id
            ).order_by("chunk_index")

            chunks_data = []
            for chunk in chunks:
                # Debug: Print the raw metadata to see what's stored
                LOG.debug(f"Chunk {chunk.id} metadata: {chunk.metadata}")

                # Get entities from metadata and ensure they're arrays
                entities = chunk.metadata.get("entities", []) if chunk.metadata else []
                questions = (
                    chunk.metadata.get("questions", []) if chunk.metadata else []
                )

                # If entities is a string (from old format), convert to array
                if isinstance(entities, str):
                    entities = entities.split("\n") if entities else []
                    entities = [e.strip() for e in entities if e.strip()]

                # If questions is a string (from old format), convert to array
                if isinstance(questions, str):
                    questions = questions.split("\n") if questions else []
                    questions = [q.strip() for q in questions if q.strip()]

                chunks_data.append(
                    {
                        "id": chunk.id,
                        "uuid": str(chunk.weaviate_uuid),
                        "text": chunk.text,
                        "questions": questions,
                        "entities": entities,
                        "chunk_index": chunk.chunk_index,
                        "source_page": chunk.source_page,
                        "preview": chunk.preview_text,
                        "created_at": chunk.created_at.isoformat(),
                        "updated_at": chunk.updated_at.isoformat(),
                    }
                )

            return JsonResponse(
                {
                    "status": "success",
                    "resource": {
                        "id": resource.id,
                        "name": resource.name,
                        "type": resource_type,
                    },
                    "chunks": chunks_data,
                }
            )

        except Exception as e:
            LOG.exception(f"Error fetching chunks for resource {resource_id}: {e}")
            return JsonResponse(
                {"status": "error", "message": "Failed to fetch chunks"}, status=500
            )


class ChunkUpdateView(LoginRequiredMixin, View):
    """View to update a specific chunk"""

    def post(self, request, chunk_id):
        try:
            # Get the chunk
            chunk = get_object_or_404(Chunk, id=chunk_id)

            # Verify user has access to this chunk's resource
            resource = chunk.resource
            if resource.bot.company != request.user.company:
                return JsonResponse(
                    {"status": "error", "message": "Access denied"}, status=403
                )

            # Parse request data
            data = json.loads(request.body)
            new_text = data.get("text", "").strip()
            new_questions = data.get("questions", [])
            new_entities = data.get("entities", [])
            new_questions = new_questions[0].split("\\n")
            new_entities = new_entities[0].split("\\n")
            # Debug: Log what we received
            LOG.debug(
                f"Update chunk {chunk_id} - received questions: {new_questions}, entities: {new_entities}"
            )

            if not new_text:
                return JsonResponse(
                    {"status": "error", "message": "Text cannot be empty"}, status=400
                )

            # Validate questions and entities are lists
            if not isinstance(new_questions, list):
                return JsonResponse(
                    {"status": "error", "message": "Questions must be a list"},
                    status=400,
                )

            if not isinstance(new_entities, list):
                return JsonResponse(
                    {"status": "error", "message": "Entities must be a list"},
                    status=400,
                )

            # Update in Weaviate first
            try:
                from rag_flow.embedding_manager import EmbeddingConfig, EmbeddingManager

                embedding_config = EmbeddingConfig.load_from_env()
                embedding_config.collection_name = f"Bot_{resource.bot.id}"
                embedding_manager = EmbeddingManager(config=embedding_config)

                # Update chunk in Weaviate
                update_success = embedding_manager.update_chunk_by_uuid(
                    str(chunk.weaviate_uuid),
                    new_text,
                    questions=new_questions,
                    entities=new_entities,
                )

                if not update_success:
                    return JsonResponse(
                        {
                            "status": "error",
                            "message": "Failed to update in vector database",
                        },
                        status=500,
                    )

            except Exception as e:
                LOG.exception(f"Error updating chunk {chunk_id} in Weaviate: {e}")
                return JsonResponse(
                    {
                        "status": "error",
                        "message": "Failed to update in vector database",
                    },
                    status=500,
                )

            # Update in Django database
            chunk.text = new_text

            # Update metadata with questions and entities
            if not chunk.metadata:
                chunk.metadata = {}

            chunk.metadata["questions"] = new_questions
            chunk.metadata["entities"] = new_entities

            # Debug: Log what we're storing
            LOG.debug(
                f"Storing in database - questions: {new_questions}, entities: {new_entities}"
            )
            LOG.debug(f"Metadata before save: {chunk.metadata}")

            chunk.save()

            # Debug: Log what was actually stored
            chunk.refresh_from_db()
            LOG.debug(f"Metadata after save: {chunk.metadata}")

            LOG.info(
                f"Successfully updated chunk {chunk_id} for user {request.user.id}"
            )

            # Ensure the returned entities are arrays
            response_entities = chunk.metadata.get("entities", [])
            response_questions = chunk.metadata.get("questions", [])

            # If they're strings, convert to arrays
            if isinstance(response_entities, str):
                response_entities = (
                    response_entities.split("\n") if response_entities else []
                )
                response_entities = [e.strip() for e in response_entities if e.strip()]

            if isinstance(response_questions, str):
                response_questions = (
                    response_questions.split("\n") if response_questions else []
                )
                response_questions = [
                    q.strip() for q in response_questions if q.strip()
                ]

            return JsonResponse(
                {
                    "status": "success",
                    "message": "Chunk updated successfully",
                    "chunk": {
                        "id": chunk.id,
                        "text": chunk.text,
                        "questions": response_questions,
                        "entities": response_entities,
                        "preview": chunk.preview_text,
                        "updated_at": chunk.updated_at.isoformat(),
                    },
                }
            )

        except json.JSONDecodeError:
            return JsonResponse(
                {"status": "error", "message": "Invalid JSON"}, status=400
            )
        except Exception as e:
            LOG.exception(f"Error updating chunk {chunk_id}: {e}")
            return JsonResponse(
                {"status": "error", "message": "Failed to update chunk"}, status=500
            )


class ChunkDeleteView(LoginRequiredMixin, View):
    """View to delete a specific chunk"""

    def post(self, request, chunk_id):
        try:
            # Get the chunk
            chunk = get_object_or_404(Chunk, id=chunk_id)

            # Verify user has access to this chunk's resource
            resource = chunk.resource
            if resource.bot.company != request.user.company:
                return JsonResponse(
                    {"status": "error", "message": "Access denied"}, status=403
                )

            # Delete from Weaviate first
            try:
                from rag_flow.embedding_manager import EmbeddingConfig, EmbeddingManager

                embedding_config = EmbeddingConfig.load_from_env()
                embedding_config.collection_name = f"Bot_{resource.bot.id}"
                embedding_manager = EmbeddingManager(config=embedding_config)

                # Delete chunk from Weaviate
                delete_success = embedding_manager.delete_chunk_by_uuid(
                    str(chunk.weaviate_uuid)
                )

                if not delete_success:
                    LOG.warning(
                        f"Could not delete chunk {chunk_id} from Weaviate, proceeding with database deletion"
                    )

            except Exception as e:
                LOG.exception(f"Error deleting chunk {chunk_id} from Weaviate: {e}")
                # Continue with database deletion even if Weaviate fails

            # Delete from Django database
            chunk_uuid = str(chunk.weaviate_uuid)
            chunk.delete()

            LOG.info(
                f"Successfully deleted chunk {chunk_id} (UUID: {chunk_uuid}) for user {request.user.id}"
            )

            return JsonResponse(
                {"status": "success", "message": "Chunk deleted successfully"}
            )

        except Exception as e:
            LOG.exception(f"Error deleting chunk {chunk_id}: {e}")
            return JsonResponse(
                {"status": "error", "message": "Failed to delete chunk"}, status=500
            )
