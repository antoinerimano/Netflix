from django.contrib import admin
from django.db.models.functions import Coalesce
from django.utils import timezone

from .campaigns import results
from .models import MailCampaign, PlaybackReport


@admin.register(PlaybackReport)
class PlaybackReportAdmin(admin.ModelAdmin):
    """"Playback problem?" reports (ROADMAP 9.8) and the provider scout's re-check of each."""
    list_display = ("created_at", "title", "season_number", "episode_number", "provider_key", "problem",
                    "profile", "checked_at", "check_result")
    list_filter = ("problem", "provider_key", "checked_at")
    search_fields = ("title__title", "provider_key")
    raw_id_fields = ("title", "profile")
    date_hierarchy = "created_at"


@admin.register(MailCampaign)
class MailCampaignAdmin(admin.ModelAdmin):
    """The monthly email (ROADMAP 9.14): it runs by itself; pause it, see the results."""
    list_display = ("month", "status", "sent", "clicked", "unsubscribed", "pause_reason", "approved_at", "finished_at")
    actions = ["approve", "pause", "resume"]
    fields = readonly_fields = ("month", "status", "pause_reason", "tested_at", "approved_at", "approved_by",
                                "resumed_at", "finished_at", "numbers")

    def has_add_permission(self, request):
        return False  # manage.py monthly_email makes them

    def has_delete_permission(self, request, obj=None):
        return False  # it knows who already got the month's email

    @admin.display(description="Sent")
    def sent(self, obj):
        return obj.sends.filter(status="sent").count()

    @admin.display(description="Clicked")
    def clicked(self, obj):
        return obj.sends.filter(clicked_at__isnull=False).count()

    @admin.display(description="Unsubscribed")
    def unsubscribed(self, obj):
        return obj.sends.filter(unsubscribed_at__isnull=False).count()

    @admin.display(description="Results")
    def numbers(self, obj):
        return results(obj)

    @admin.action(description="Start now, without waiting for the day after the tests", permissions=["change"])
    def approve(self, request, queryset):
        n = queryset.filter(status=MailCampaign.DRAFT, tested_at__isnull=False).update(
            status=MailCampaign.APPROVED, approved_at=timezone.now(), approved_by=request.user)
        self.message_user(request, f"{n} started: the next daily run sends it." if n else
                          "Nothing started: only an email that was tested and hasn't started can be.")

    @admin.action(description="Pause (or skip a month that hasn't started)", permissions=["change"])
    def pause(self, request, queryset):
        n = queryset.filter(status__in=[MailCampaign.DRAFT, MailCampaign.APPROVED]).update(
            status=MailCampaign.PAUSED, pause_reason=f"Paused by {request.user}"[:300])
        self.message_user(request, f"{n} paused.")

    @admin.action(description="Resume after a pause", permissions=["change"])
    def resume(self, request, queryset):
        n = queryset.filter(status=MailCampaign.PAUSED).update(
            status=MailCampaign.APPROVED, pause_reason="", resumed_at=timezone.now(),
            approved_at=Coalesce("approved_at", timezone.now()))
        self.message_user(request, f"{n} resumed: the next daily run goes on.")
