# apps/platforms/views.py
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Prefetch, Q
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, ListView, UpdateView, View

from .forms import PlatformCredentialForm, PlatformInstanceForm
from .models import Platform, PlatformCredential, PlatformInstance


class PlatformListView(LoginRequiredMixin, ListView):
    model = Platform
    template_name = "platforms/list.html"
    context_object_name = "platforms"

    def get_queryset(self):
        # Get instances for user's company with their credentials
        instances_prefetch = Prefetch(
            "platforminstance_set",
            queryset=PlatformInstance.objects.filter(
                company=self.request.user.company, is_active=True
            ).prefetch_related("credentials"),
            to_attr="company_instances",
        )

        return (
            Platform.objects.filter(is_active=True)
            .annotate(
                total_instances=Count("platforminstance"),
                company_instance_count=Count(
                    "platforminstance",
                    filter=Q(
                        platforminstance__company=self.request.user.company,
                        platforminstance__is_active=True,
                    ),
                ),
            )
            .prefetch_related(instances_prefetch, "credential_definitions")
            .order_by("name")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # Add counts for summary
        context["total_instances"] = PlatformInstance.objects.filter(
            company=self.request.user.company, is_active=True
        ).count()

        # Check for instances that might be missing required credentials
        incomplete_instances = (
            PlatformInstance.objects.filter(
                company=self.request.user.company, is_active=True
            )
            .annotate(
                required_creds=Count(
                    "platform__credential_definitions",
                    filter=Q(platform__credential_definitions__is_required=True),
                ),
                actual_creds=Count("credentials"),
            )
            .filter(actual_creds__lt=F("required_creds"))
            .count()
        )

        context["incomplete_instances"] = incomplete_instances
        return context


class PlatformInstanceFormView(LoginRequiredMixin):
    model = PlatformInstance
    template_name = "platforms/instance_form.html"
    form_class = PlatformInstanceForm
    success_url = reverse_lazy("platform_instance_list")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["company"] = self.request.user.company
        return kwargs

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # Handle different scenarios for showing credential fields
        if hasattr(self, "object") and self.object:
            # Edit mode
            context["credentials"] = self.object.credentials.all()
            context["credential_definitions"] = (
                self.object.platform.credential_definitions.all()
            )
            context["is_edit_mode"] = True
        elif hasattr(self.get_form(), "credential_definitions"):
            # Form was invalid, maintain credential fields
            context["credential_definitions"] = self.get_form().credential_definitions
            context["is_edit_mode"] = bool(self.object and self.object.pk)
        elif self.request.POST.get("platform"):
            # Form submission with platform selected
            try:
                platform = Platform.objects.get(id=self.request.POST.get("platform"))
                context["credential_definitions"] = (
                    platform.credential_definitions.all()
                )
                context["is_edit_mode"] = bool(self.object and self.object.pk)
            except Platform.DoesNotExist:
                pass
        elif self.request.GET.get("platform"):
            # Initial load with platform pre-selected
            try:
                platform = Platform.objects.get(id=self.request.GET.get("platform"))
                context["credential_definitions"] = (
                    platform.credential_definitions.all()
                )
                context["is_edit_mode"] = False
            except Platform.DoesNotExist:
                pass

        return context

    def form_invalid(self, form):
        # Ensure credential fields are maintained
        return self.render_to_response(self.get_context_data(form=form))

    def process_credentials(self, form):
        try:
            with transaction.atomic():
                platform = form.cleaned_data.get("platform") or self.object.platform

                # Save the instance first
                self.object = form.save()

                # Process credentials
                for cred_def in platform.credential_definitions.all():
                    # Skip auto-generated web_api_key
                    if (
                        platform.name.lower() == "web"
                        and cred_def.key_name == "web_api_key"
                    ):
                        continue

                    cred_value = self.request.POST.get(f"credential_{cred_def.id}")

                    # Skip empty non-required credentials
                    if not cred_value and not cred_def.is_required:
                        continue

                    try:
                        # Get or create credential
                        cred, created = PlatformCredential.objects.get_or_create(
                            platform_instance=self.object,
                            credential_definition=cred_def,
                            defaults={"value": cred_value},
                        )

                        # Update existing credential if needed
                        if not created and cred_value:
                            cred.value = cred_value
                            cred.save()

                    except IntegrityError as e:
                        raise ValidationError(
                            {
                                "platform": f"Error saving credential {cred_def.key_name}. The value must be unique."
                            }
                        )

                messages.success(
                    self.request,
                    f'Platform instance "{self.object.name}" was successfully saved.',
                )
                return HttpResponseRedirect(self.get_success_url())

        except IntegrityError as e:
            error_message = str(e)

            if (
                "unique constraint" in error_message.lower()
                and "name" in error_message.lower()
            ):
                form.add_error(
                    "name",
                    "An instance with this name already exists. Please choose a different name.",
                )
            else:
                form.add_error(
                    "platform",
                    "These credentials are already in use. Please use different credentials or update the existing instance.",
                )

            return self.form_invalid(form)

        except ValidationError as e:
            if hasattr(e, "message_dict"):
                for field, errors in e.message_dict.items():
                    form.add_error(field, errors)
            else:
                form.add_error("platform", str(e))

            return self.form_invalid(form)

        except Exception as e:
            form.add_error(None, f"An unexpected error occurred: {str(e)}")
            return self.form_invalid(form)


class PlatformInstanceCreateView(PlatformInstanceFormView, CreateView):
    def form_valid(self, form):
        form.instance.company = self.request.user.company
        return self.process_credentials(form)


class PlatformInstanceUpdateView(PlatformInstanceFormView, UpdateView):
    def get_queryset(self):
        return super().get_queryset().filter(company=self.request.user.company)

    def form_valid(self, form):
        return self.process_credentials(form)


class PlatformInstanceDeleteView(LoginRequiredMixin, DeleteView):
    model = PlatformInstance
    success_url = reverse_lazy("platform_instance_list")

    def get_queryset(self):
        return super().get_queryset().filter(company=self.request.user.company)

    def delete(self, request, *args, **kwargs):
        instance = self.get_object()
        try:
            # Check for active integrations
            if instance.botintegration_set.exists():
                messages.error(
                    request,
                    f'Cannot delete "{instance.name}" because it has active bot integrations. '
                    "Please remove all integrations first.",
                )
                return HttpResponseRedirect(self.success_url)

            response = super().delete(request, *args, **kwargs)
            messages.success(
                request,
                f'Platform instance "{instance.name}" was successfully deleted.',
            )
            return response

        except PermissionDenied:
            messages.error(
                request,
                "You don't have permission to delete this instance. "
                "Please contact your administrator if you believe this is a mistake.",
            )
            return HttpResponseRedirect(self.success_url)
        except Exception as e:
            messages.error(
                request,
                f"An error occurred while deleting the instance: {str(e)}. "
                "Please try again or contact support.",
            )
            return HttpResponseRedirect(self.success_url)


class PlatformCredentialsView(LoginRequiredMixin, View):
    def get(self, request):
        platform_id = request.GET.get("platform")
        if not platform_id:
            return HttpResponse("Platform ID is required", status=400)

        try:
            platform = get_object_or_404(Platform, id=platform_id)
            credential_definitions = platform.credential_definitions.all()

            return render(
                request,
                "platforms/credential_fields.html",
                {
                    "credential_definitions": credential_definitions,
                },
            )
        except Platform.DoesNotExist:
            return HttpResponse("Platform not found", status=404)
        except Exception as e:
            return HttpResponse(f"Error loading credentials: {str(e)}", status=500)
