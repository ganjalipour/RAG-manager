import csv
import json
import logging
import time
from datetime import datetime, timedelta

from deep_translator import GoogleTranslator
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.views.generic import ListView, TemplateView

# Import Bitrix API functions
from apis.bitrix_api import (
    get_all_new_leads,
    get_contact_phones,
    get_lead_phone_numbers,
)
from config import settings
from llm_toolkit import LLMFactory
from logger import LOG
from utils import get_conf

from .models import Bot, Call
from .utils import create_sip_participant, update_call_status

logger = logging.getLogger(__name__)
openai_chat_model = LLMFactory.create_model().get_model(top_p=float(get_conf("TOP_P")))


class CallsView(LoginRequiredMixin, ListView):
    model = Call
    template_name = "calls/calls.html"
    context_object_name = "calls"
    paginate_by = 10

    def test_func(self):
        return self.request.user.is_staff or self.request.user.is_superuser

    def get_queryset(self):
        queryset = (
            Call.objects.filter(bot__company=self.request.user.company)
            .select_related("bot", "initiator_user")
            .order_by("-call_start_time")
        )

        # Search filtering
        search = self.request.GET.get("search")
        if search:
            queryset = queryset.filter(
                Q(called_number__icontains=search)
                | Q(receiver_name__icontains=search)
                | Q(bot__name__icontains=search)
            )

        # Status filtering
        status = self.request.GET.get("status")
        if status:
            if status == "completed":
                queryset = queryset.filter(status="completed")
            elif status == "Not ANSWERED":
                queryset = queryset.filter(status="Not ANSWERED")
            elif status == "ongoing":
                queryset = queryset.filter(status="ONGOING")
            elif status == "initiated":
                queryset = queryset.filter(status="INITIATED")
            elif status == "failed":

                queryset = queryset.filter(
                    Q(status="failed") | Q(status__isnull=True) | Q(status="")
                )
            else:

                queryset = queryset.filter(status=status)

        # Language filtering
        language = self.request.GET.get("language")
        if language:
            queryset = queryset.filter(call_language__iexact=language.strip())

        # Date filtering
        date_filter = self.request.GET.get("date")
        if date_filter:
            now = timezone.now()
            today = now.date()
            if date_filter == "today":
                start_of_day = timezone.make_aware(
                    datetime.combine(today, datetime.min.time())
                )
                end_of_day = timezone.make_aware(
                    datetime.combine(today, datetime.max.time())
                )
                queryset = queryset.filter(
                    call_start_time__range=[start_of_day, end_of_day]
                )
            elif date_filter == "week":
                week_ago = today - timedelta(days=7)
                start_of_week = timezone.make_aware(
                    datetime.combine(week_ago, datetime.min.time())
                )
                queryset = queryset.filter(call_start_time__gte=start_of_week)
            elif date_filter == "month":
                month_ago = today - timedelta(days=30)
                start_of_month = timezone.make_aware(
                    datetime.combine(month_ago, datetime.min.time())
                )
                queryset = queryset.filter(call_start_time__gte=start_of_month)

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # Add additional context
        context["bots"] = Bot.objects.filter(company=self.request.user.company)
        context["sip_trunk_id"] = settings.SIP_TRUNK_ID
        context["language_choices"] = (
            Call.objects.exclude(call_language__isnull=True)
            .exclude(call_language__exact="")
            .values_list("call_language", flat=True)
            .distinct()
            .order_by("call_language")
        )

        # Get all calls for metrics
        all_calls = Call.objects.filter(bot__company=self.request.user.company)

        context["metrics"] = {
            "ongoing": all_calls.filter(status="ONGOING").count(),
            "initiated": all_calls.filter(status="INITIATED").count(),
            "completed": all_calls.filter(status="COMPLETED").count(),
            "no_answer": all_calls.filter(status="Not ANSWERED").count(),
            "failed": all_calls.filter(
                Q(status="failed") | Q(status__isnull=True) | Q(status="")
            ).count(),
        }

        return context

    def get(self, request, *args, **kwargs):
        # Handle CSV export
        if request.GET.get("export") == "csv":
            return self.export_csv()
        return super().get(request, *args, **kwargs)

    def export_csv(self):
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="calls.csv"'

        writer = csv.writer(response)
        writer.writerow(
            [
                "Call ID",
                "Called Number",
                "Recipient Name",
                "Bot Name",
                "Status",
                "Duration",
                "Start Time",
                "End Time",
                "Transcript",
            ]
        )

        calls = self.get_queryset()
        for call in calls:
            writer.writerow(
                [
                    str(call.id),
                    call.called_number,
                    call.receiver_name or "N/A",
                    call.bot.name,
                    call.status or "N/A",
                    call.duration or 0,
                    call.call_start_time.strftime("%Y-%m-%d %H:%M:%S"),
                    (
                        call.call_end_time.strftime("%Y-%m-%d %H:%M:%S")
                        if call.call_end_time
                        else "N/A"
                    ),
                    call.transcript or "N/A",
                ]
            )

        return response

    def post(self, request, *args, **kwargs):
        try:
            data = json.loads(request.body)
            action = data.get("action")

            # Debug logging
            logger.info(f"Received action: {action}")
            logger.info(f"Request data: {data}")

            if action == "make_call":
                return self.handle_make_call(data)
            elif action == "fetch_leads":
                return self.handle_fetch_leads()
            elif action == "make_lead_calls":
                return self.handle_make_lead_calls(data)
            elif action is None:

                return self.handle_legacy_sip_call(data)
            else:
                return JsonResponse({"error": f"Unknown action: {action}"}, status=400)

        except json.JSONDecodeError:
            return JsonResponse({"error": "Invalid JSON"}, status=400)
        except Exception as e:
            logger.exception(f"Error in CallsView POST: {e}")
            return JsonResponse({"error": str(e)}, status=500)

    def handle_legacy_sip_call(self, data):
        """Handle the original SIP call format - EXACTLY LIKE YOUR OLD WORKING CODE"""
        try:
            required_fields = ["sip_trunk_id", "sip_call_to", "receiver_name", "bot_id"]
            if not all(key in data for key in required_fields):
                return JsonResponse({"message": "Missing required fields"}, status=400)

            bot = get_object_or_404(
                Bot, id=data["bot_id"], company=self.request.user.company
            )

            sip_data = {
                "sip_trunk_id": data["sip_trunk_id"],
                "sip_call_to": data["sip_call_to"],
                "room_name": f"call_{int(time.time())}|{bot.id}|{data.get('call_language', '')}",
                "participant_identity": f"{self.request.user.id}",
                "participant_name": data["receiver_name"],
                "play_dialtone": True,
            }

            sip_result = create_sip_participant(sip_data)
            
            if not sip_result.get("success", False):
                error_msg = sip_result.get("error", "Unknown SIP creation error")
                logger.error(f"Failed to create SIP participant: {error_msg}")
                return JsonResponse({"message": f"Error creating SIP call: {error_msg}"}, status=500)

            call = Call.objects.create(
                initiator_user=self.request.user,
                bot=bot,
                called_number=data["sip_call_to"],
                receiver_name=data["receiver_name"],
                status="INITIATED",
                call_language=data.get("call_language", ""),
            )

            return JsonResponse(
                {
                    "message": "SIP call initiated successfully",
                    "call_id": call.id,
                }
            )
        except Exception as e:
            return JsonResponse({"message": f"Error: {str(e)}"}, status=500)

    def handle_make_call(self, data):
        """Handle individual call creation for new format"""
        sip_call_to = data.get("sip_call_to")
        receiver_name = data.get("receiver_name")
        bot_id = data.get("bot_id")
        call_language = data.get("call_language", "Turkish")

        # Validate required fields
        if not all([sip_call_to, receiver_name, bot_id]):
            return JsonResponse({"error": "Missing required fields"}, status=400)

        try:
            bot = Bot.objects.get(id=bot_id, company=self.request.user.company)
        except Bot.DoesNotExist:
            return JsonResponse({"error": "Bot not found"}, status=404)

        # Create SIP call
        sip_data = {
            "sip_trunk_id": settings.SIP_TRUNK_ID,
            "sip_call_to": sip_call_to,
            "room_name": f"call_{int(time.time())}|{bot.id}|{call_language}",
            "participant_identity": f"{self.request.user.id}",
            "participant_name": receiver_name,
            "play_dialtone": True,
        }

        sip_result = create_sip_participant(sip_data)
        
        if not sip_result.get("success", False):
            error_msg = sip_result.get("error", "Unknown SIP creation error")
            logger.error(f"Failed to create SIP participant: {error_msg}")
            return JsonResponse({"error": f"Failed to initiate call: {error_msg}"}, status=500)

        # Create call record
        call = Call.objects.create(
            called_number=sip_call_to,
            receiver_name=receiver_name,
            bot=bot,
            initiator_user=self.request.user,
            call_language=call_language,
            status="INITIATED",
        )

        return JsonResponse(
            {
                "message": f"Call initiated successfully to {receiver_name}",
                "call_id": call.id,
            }
        )

    def handle_fetch_leads(self):
        """Fetch leads from Bitrix24"""
        try:
            leads = get_lead_phone_numbers()
            return JsonResponse({"leads": leads, "count": len(leads)})
        except Exception as e:
            logger.exception(f"Error fetching leads: {e}")
            return JsonResponse(
                {"error": f"Failed to fetch leads: {str(e)}"}, status=500
            )

    def handle_make_lead_calls(self, data):
        """Make calls to selected leads"""
        try:
            selected_leads = data.get("selected_leads", [])
            bot_id = data.get("bot_id")
            call_language = data.get("call_language", "Turkish")

            if not selected_leads:
                return JsonResponse({"error": "No leads selected"}, status=400)

            if not bot_id:
                return JsonResponse({"error": "Bot not selected"}, status=400)

            try:
                bot = Bot.objects.get(id=bot_id, company=self.request.user.company)
            except Bot.DoesNotExist:
                return JsonResponse({"error": "Bot not found"}, status=404)

            results = []
            successful_calls = 0

            for lead_data in selected_leads:
                lead_id = lead_data.get("lead_id")
                phone = lead_data.get("phone")
                name = lead_data.get("name", "Unknown")

                if not phone:
                    continue

                # Create SIP call for each lead
                sip_data = {
                    "sip_trunk_id": settings.SIP_TRUNK_ID,
                    "sip_call_to": phone,
                    "room_name": f"call_{int(time.time())}|{bot.id}|{call_language}",
                    "participant_identity": f"{self.request.user.id}",
                    "participant_name": name,
                    "play_dialtone": True,
                }

                sip_result = create_sip_participant(sip_data)
                
                if sip_result.get("success", False):
                    call_status = "INITIATED"
                    successful_calls += 1
                else:
                    error_msg = sip_result.get("error", "Unknown SIP creation error")
                    logger.error(f"Error creating SIP call for {phone}: {error_msg}")
                    call_status = "failed"

                # Create call record
                call = Call.objects.create(
                    called_number=phone,
                    receiver_name=name,
                    bot=bot,
                    initiator_user=self.request.user,
                    call_language=call_language,
                    status=call_status,
                )

                results.append(
                    {
                        "lead_id": lead_id,
                        "phone": phone,
                        "name": name,
                        "call_id": call.id,
                        "status": call_status,
                    }
                )

            return JsonResponse(
                {
                    "message": f"Successfully initiated {successful_calls} out of {len(selected_leads)} calls",
                    "results": results,
                }
            )

        except Exception as e:
            logger.exception(f"Error making lead calls: {e}")
            return JsonResponse(
                {"error": f"Failed to make calls: {str(e)}"}, status=500
            )


class LeadsView(LoginRequiredMixin, UserPassesTestMixin, TemplateView):
    template_name = "calls/leads.html"

    def test_func(self):
        return (
            hasattr(self.request.user, "company")
            and self.request.user.company is not None
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # Add bots to context for the dropdowns
        if hasattr(self.request.user, "company") and self.request.user.company:
            context["bots"] = Bot.objects.filter(company=self.request.user.company)
        else:
            context["bots"] = Bot.objects.none()

        return context

    def post(self, request, *args, **kwargs):
        """Handle AJAX requests for lead management"""
        try:
            data = json.loads(request.body)
            action = data.get("action")

            if action == "fetch_leads":
                return self.handle_fetch_leads()
            elif action == "make_call":
                return self.handle_make_call(data)
            elif action == "make_lead_calls":
                return self.handle_make_lead_calls(data)
            else:
                return JsonResponse({"error": "Invalid action"}, status=400)

        except json.JSONDecodeError:
            return JsonResponse({"error": "Invalid JSON"}, status=400)
        except Exception as e:
            logger.exception(f"Error in LeadsView POST: {e}")
            return JsonResponse({"error": str(e)}, status=500)

    def handle_fetch_leads(self):
        """Fetch leads from Bitrix24"""
        try:
            leads = get_lead_phone_numbers()
            return JsonResponse({"leads": leads, "count": len(leads)})
        except Exception as e:
            logger.exception(f"Error fetching leads: {e}")
            return JsonResponse(
                {"error": f"Failed to fetch leads: {str(e)}"}, status=500
            )

    def handle_make_call(self, data):
        """Handle individual call creation"""
        sip_call_to = data.get("sip_call_to")
        receiver_name = data.get("receiver_name")
        bot_id = data.get("bot_id")
        call_language = data.get("call_language", "Turkish")

        # Validate required fields
        if not all([sip_call_to, receiver_name, bot_id]):
            return JsonResponse({"error": "Missing required fields"}, status=400)

        try:
            bot = Bot.objects.get(id=bot_id, company=self.request.user.company)
        except Bot.DoesNotExist:
            return JsonResponse({"error": "Bot not found"}, status=404)

        # Create SIP call using your existing logic
        sip_data = {
            "sip_trunk_id": settings.SIP_TRUNK_ID,
            "sip_call_to": sip_call_to,
            "room_name": f"call_{int(time.time())}|{bot.id}|{call_language}",
            "participant_identity": f"{self.request.user.id}",
            "participant_name": receiver_name,
            "play_dialtone": True,
        }

        sip_result = create_sip_participant(sip_data)
        
        if not sip_result.get("success", False):
            error_msg = sip_result.get("error", "Unknown SIP creation error")
            logger.error(f"Failed to create SIP participant: {error_msg}")
            return JsonResponse({"error": f"Failed to initiate call: {error_msg}"}, status=500)

        # Create call record
        call = Call.objects.create(
            called_number=sip_call_to,
            receiver_name=receiver_name,
            bot=bot,
            initiator_user=self.request.user,
            call_language=call_language,
            status="INITIATED",
        )

        return JsonResponse(
            {
                "message": f"Call initiated successfully to {receiver_name}",
                "call_id": call.id,
            }
        )

    def handle_make_lead_calls(self, data):
        """Make calls to selected leads"""
        try:
            selected_leads = data.get("selected_leads", [])
            bot_id = data.get("bot_id")
            call_language = data.get("call_language", "Turkish")

            if not selected_leads:
                return JsonResponse({"error": "No leads selected"}, status=400)

            if not bot_id:
                return JsonResponse({"error": "Bot not selected"}, status=400)

            try:
                bot = Bot.objects.get(id=bot_id, company=self.request.user.company)
            except Bot.DoesNotExist:
                return JsonResponse({"error": "Bot not found"}, status=404)

            results = []
            successful_calls = 0
            for lead_data in selected_leads:
                lead_id = lead_data.get("lead_id")
                phone = lead_data.get("phone")
                name = lead_data.get("name", "Unknown")

                if not phone:
                    continue

                # Create SIP call for each lead
                sip_data = {
                    "sip_trunk_id": settings.SIP_TRUNK_ID,
                    "sip_call_to": phone,
                    "room_name": f"call_{int(time.time())}|{bot.id}|{call_language}",
                    "participant_identity": f"{self.request.user.id}",
                    "participant_name": name,
                    "play_dialtone": True,
                }

                sip_result = create_sip_participant(sip_data)
                
                if sip_result.get("success", False):
                    call_status = "INITIATED"
                    successful_calls += 1
                else:
                    error_msg = sip_result.get("error", "Unknown SIP creation error")
                    logger.error(f"Error creating SIP call for {phone}: {error_msg}")
                    call_status = "failed"

                # Create call record
                call = Call.objects.create(
                    called_number=phone,
                    receiver_name=name,
                    bot=bot,
                    initiator_user=self.request.user,
                    call_language=call_language,
                    status=call_status,
                )

                results.append(
                    {
                        "lead_id": lead_id,
                        "phone": phone,
                        "name": name,
                        "call_id": call.id,
                        "status": call_status,
                    }
                )

            return JsonResponse(
                {
                    "message": f"Successfully initiated {successful_calls} out of {len(selected_leads)} calls",
                    "results": results,
                }
            )

        except Exception as e:
            logger.exception(f"Error making lead calls: {e}")
            return JsonResponse(
                {"error": f"Failed to make calls: {str(e)}"}, status=500
            )


@csrf_exempt
@require_http_methods(["POST"])
def call_callback(request):
    """
    Voice call completion callback endpoint.

    This endpoint receives webhook data from voice agents when a call is completed.
    It processes the conversation history, extracts the transcript, and updates
    the call status in the database.

    Expected POST payload:
    {
        "bot_id": int,                    # Required: Bot ID that made the call
        "status": str,                    # Optional: Call completion status
        "history": [                      # Optional: Conversation history
            {
                "role": str,              # "user" or "assistant"
                "content": str             # Message content
            }
        ],
        "call_duration": int,             # Optional: Call duration in seconds
        "end_time": str                   # Optional: Call end timestamp
    }

    Args:
        request (HttpRequest): Django HTTP request containing JSON payload

    Returns:
        JsonResponse: Success response with chat_id or error message
            - 200: {"message": "Conversation saved", "chat_id": int}
            - 400: {"error": "Malformed history items"} or {"error": "Missing bot_id"}
            - 404: {"error": "Bot not found"}
            - 500: {"error": "Internal server error message"}
    """
    LOG.info("Voice webhook called")
    LOG.debug(f"Request headers: {dict(request.headers)}")
    LOG.debug(f"Request content type: {request.content_type}")
    LOG.debug(f"Raw request body: {request.body}")

    try:
        data = json.loads(request.body)
        LOG.info(f"Parsed webhook data: {data}")
        LOG.debug(f"Data keys received: {list(data.keys())}")

        transcript = ""
        if "history" in data and isinstance(data["history"], list):
            LOG.debug(f"Processing history with {len(data['history'])} items")
            if not all(
                "role" in item and "content" in item for item in data["history"]
            ):
                LOG.error("Malformed history items - missing role or content")
                return JsonResponse({"error": "Malformed history items"}, status=400)

            transcript = "; ".join(
                f"{item['role']}: {item['content']}" for item in data["history"]
            )
            LOG.debug(f"Generated transcript length: {len(transcript)} chars")
        else:
            LOG.warning("No history data found in webhook payload")

        if "bot_id" not in data:
            LOG.error("Missing bot_id in webhook data")
            return JsonResponse({"error": "Missing bot_id"}, status=400)

        bot_id = data["bot_id"]
        LOG.info(f"Processing webhook for bot_id: {bot_id}")
        call_id = data["call_id"]

        try:
            bot = Bot.objects.get(id=bot_id)
            LOG.debug(f"Found bot: {bot.name} (id: {bot.id})")
        except Bot.DoesNotExist:
            LOG.error(f"Bot not found for id: {bot_id}")
            return JsonResponse({"error": "Bot not found"}, status=404)

        LOG.info(
            f"Updating call status with data: status={data.get('status')}, duration={data.get('call_duration')}, end_time={data.get('end_time')}"
        )

        update_status = update_call_status(
            bot_id=bot_id,
            call_id=call_id,
            status=data.get("status"),
            transcript=transcript,
            duration=data.get("call_duration"),
            call_end_time=data.get("end_time"),
        )

        LOG.info(f"Call status updated? {update_status}")
        return JsonResponse({"message": "Conversation saved", "status": update_status})

    except json.JSONDecodeError as e:
        LOG.error(f"JSON decode error in voice webhook: {e}")
        LOG.debug(f"Failed to parse body: {request.body}")
        return JsonResponse({"error": "Invalid JSON payload"}, status=400)
    except Exception as e:
        LOG.exception(f"Voice webhook error: {e}")
        LOG.error(f"Error type: {type(e).__name__}")
        LOG.error(f"Error details: {str(e)}")
        return JsonResponse({"error": str(e)}, status=500)


@csrf_exempt
@require_http_methods(["POST"])
def translate_to_turkish(request):
    """Translate text to Turkish"""
    try:
        data = json.loads(request.body)
        text = data.get("text", "")

        if not text:
            return JsonResponse({"error": "No text provided"}, status=400)

        translated = GoogleTranslator(source="auto", target="tr").translate(text)

        if isinstance(translated, str):
            response = JsonResponse({"translatedText": translated})
        else:
            response = JsonResponse({"translatedText": str(translated)})

        response["Content-Type"] = "application/json; charset=utf-8"
        return response

    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON data"}, status=400)
    except Exception as e:
        LOG.exception(f"Translation error: {e}")
        return JsonResponse({"error": f"Internal error: {str(e)}"}, status=500)
