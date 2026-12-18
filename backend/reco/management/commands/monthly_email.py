"""
manage.py monthly_email: the monthly email, one step a day (reco/campaigns.py). From cron, every day.
  (nothing)       what's due today: the month's tests, the approved emails, the results
  --status        where things are; sends nothing
  --test EMAIL    the three versions to this address; sends nothing to anyone else
Approve / pause / resume: the admin, Mail campaigns.
"""
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from reco import campaigns
from reco.models import MailCampaign
from users.checkup import staff_emails
from users.jobs import tracked


REMIND_EVERY = 3  # days, while the month's email waits for approval


def admin_url():
    return f"{settings.SITE_URL.rstrip('/')}/{settings.ADMINADMIN_URL.strip('/')}/reco/mailcampaign/"


def tell_staff(subject, text):
    """From the usual account, like the check-up."""
    to = staff_emails()
    if to:
        send_mail(subject, text, None, to)


class Command(BaseCommand):
    help = "The monthly email: prepare it, send the approved one little by little, report."

    def add_arguments(self, p):
        p.add_argument("--status", action="store_true", help="print where things are, send nothing")
        p.add_argument("--test", metavar="EMAIL", help="send the three versions to this address only")

    def handle(self, *args, **o):
        if o["status"]:
            self.status()
        elif o["test"]:
            month = timezone.localdate().replace(day=1)
            campaign = MailCampaign.objects.filter(month=month).first() or MailCampaign(month=month)
            try:
                self.stdout.write(f"{campaigns.send_tests(campaign, [o['test']])} test emails sent.")
            except campaigns.NotConfigured as exc:
                raise CommandError(str(exc))
        else:
            self.run()

    def status(self):
        for c in MailCampaign.objects.order_by("-month")[:6]:
            self.stdout.write(f"{c} ({c.get_status_display()}) {c.pause_reason}\n{campaigns.results(c)}\n")
        self.stdout.write(f"People a new campaign would reach: {len(campaigns.recipients())}")

    @tracked("monthly_email")  # JobRun: shown on the admin dashboard
    def run(self):
        now = timezone.now()
        try:
            self.draft(now)
            self.send(now)
        except campaigns.NotConfigured as exc:
            raise CommandError(str(exc))
        self.report(now)

    def draft(self, now):
        today = timezone.localdate(now)
        month = today.replace(day=1)
        MailCampaign.objects.filter(status=MailCampaign.DRAFT, month__lt=month).update(status=MailCampaign.EXPIRED)
        if today.day < campaigns.DRAFT_DAY:
            return
        campaigns.connection()  # no settings: no draft either
        campaign, _ = MailCampaign.objects.get_or_create(month=month)
        if campaign.status != MailCampaign.DRAFT:
            return
        if campaign.tested_at:
            days = (now + timedelta(hours=1) - campaign.tested_at).days  # the cron isn't to the second
            if days and days % REMIND_EVERY == 0:
                tell_staff(f"Still to approve: the email for {campaign}",
                           f"Nobody gets this month's email until you approve it:\n{admin_url()}")
                self.stdout.write(f"{campaign}: still waiting for approval, staff reminded.")
            return
        people = len(campaigns.recipients(campaign, now))
        sent = campaigns.send_tests(campaign, staff_emails())
        if not sent:
            self.stdout.write("No staff account, or no title to show: no test sent.")
            return
        campaign.tested_at = now
        campaign.save(update_fields=["tested_at"])
        days = -(-people // settings.CAMPAIGN_DAILY_LIMIT)
        text = (f"The email for {campaign} is ready for {people} people (about {days} days, "
                f"{settings.CAMPAIGN_DAILY_LIMIT} a day).\nIts three versions were just sent to you as tests.\n\n"
                f"Nothing leaves until you approve it:\n{admin_url()}\n"
                "Tick the campaign, choose \"Approve\" in the Action list, then Go.")
        if not settings.CAMPAIGN_POSTAL_ADDRESS:
            text += ("\n\nMissing: CAMPAIGN_POSTAL_ADDRESS (backend/.env). The law (Canada, US) asks for a "
                     "postal address in these emails.")
        tell_staff(f"To approve: the email for {campaign}", text)
        self.stdout.write(f"{campaign}: {sent} tests sent, waiting for approval ({people} people).")

    def send(self, now):
        campaign = MailCampaign.objects.filter(status=MailCampaign.APPROVED).order_by("month").first()
        if not campaign:
            self.stdout.write("No approved campaign: nothing to send.")
            return
        if self.paused(campaign):
            return
        result = campaigns.send_batch(campaign, now=now)
        self.stdout.write(f"{campaign}: {result['sent']} sent, {result['failed']} refused, {result['left']} left.")
        if self.paused(campaign):
            return
        if result["stopped"]:
            raise CommandError(f"Stopped for today, goes on tomorrow. {result['stopped']}")
        if not result["left"]:
            MailCampaign.objects.filter(pk=campaign.pk, status=MailCampaign.APPROVED).update(
                status=MailCampaign.DONE, finished_at=timezone.now())

    def paused(self, campaign):
        report = campaigns.brevo_report(campaign)
        if settings.BREVO_API_KEY and report is None:
            self.stdout.write("No statistics from Brevo: bounces and spam complaints not checked.")
        reason = campaigns.stop_reason(campaign, report)
        if not reason:
            return False
        campaign.status, campaign.pause_reason = MailCampaign.PAUSED, reason[:300]
        campaign.save(update_fields=["status", "pause_reason"])
        tell_staff(f"Paused: the email for {campaign}",
                   f"The email for {campaign} was stopped: {reason}.\n\n{campaigns.results(campaign)}\n\n{admin_url()}")
        self.stdout.write(f"{campaign} paused: {reason}.")
        return True

    def report(self, now):
        for campaign in MailCampaign.objects.filter(
            status=MailCampaign.DONE, reported_at__isnull=True, finished_at__lte=now - campaigns.REPORT_AFTER,
        ):
            tell_staff(f"Results: the email for {campaign}", f"{campaigns.results(campaign)}\n\n{admin_url()}")
            campaign.reported_at = now
            campaign.save(update_fields=["reported_at"])
            self.stdout.write(f"{campaign}: results sent.")
