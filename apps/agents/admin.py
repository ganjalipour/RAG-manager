from django.contrib import admin

from .models import Call


@admin.register(Call)
class CallHistoryAdmin(admin.ModelAdmin):
    list_display = (
        "bot",
        "called_number",
        "receiver_name",
        "status",
        "duration",
        "call_start_time",
        "call_end_time",
    )
    list_filter = ("bot", "status")
    search_fields = ("called_number", "receiver_name", "bot__name", "transcript")
    readonly_fields = ("call_start_time", "call_end_time", "duration")
