"""ROADMAP 9.14, the monthly email: who gets it, what's in it, and that nothing leaves by mistake."""
import smtplib
from datetime import timedelta
from io import StringIO
from unittest import mock

import numpy as np
from django.contrib.admin.sites import site
from django.core import mail
from django.core.cache import cache
from django.core.mail.backends.locmem import EmailBackend
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from users.models import Profile, Title, TitleTranslation, User

from . import campaigns, views
from .models import MailCampaign, MailSend, TitleAction, TitleEmbedding, TitleRating, WatchEvent
from .views import MODEL_NAME

SMTP = "django.core.mail.backends.smtp.EmailBackend"
MID_MONTH = timezone.now().replace(day=10, hour=15)


@override_settings(CAMPAIGN_FROM_EMAIL="Taurus <news@example.test>", CAMPAIGN_DAILY_LIMIT=290, BREVO_API_KEY="",
                   SITE_URL="https://site.test", FRONTEND_URL="https://site.test", CAMPAIGN_POSTAL_ADDRESS="")
class CampaignTests(TestCase):
    def setUp(self):
        cache.clear()
        views._emb_cache.clear()  # kept per process: ids come back from one test to the next
        self.pop = 1000
        self.month = timezone.localdate().replace(day=1)

    def make(self, name, genre="Action", maturity=2, vector=None, **kw):
        self.pop -= 1
        t = Title.objects.create(
            type=kw.pop("type", "movie"), title=name, genre=genre, primary_genre_norm=genre.split(",")[0].lower(),
            original_language="en", vote_count=5000, poster="https://image.tmdb.org/t/p/original/x.jpg",
            landscape_image="https://image.tmdb.org/t/p/original/y.jpg", vote_average=7.5, popularity=self.pop,
            maturity=maturity, release_date=kw.pop("release_date", "2000-01-01"), release_year=2000, **kw)
        if vector:
            TitleEmbedding.objects.create(title=t, model_name=MODEL_NAME, dim=len(vector),
                                          vector_blob=np.array(vector, dtype=np.float32).tobytes())
        return t

    def person(self, name, yes=True, lang="en", seen_days_ago=None, title=None, **profile):
        user = User.objects.create_user(f"{name.lower()}@example.test", name, "pw-123-abc!", monthly_email=yes)
        p = Profile.objects.create(user=user, name=name, language_preference=lang, **profile)
        if seen_days_ago is not None:
            a = TitleAction.objects.create(profile=p, title=title or Title.objects.first(), action="click", session_id="s")
            TitleAction.objects.filter(id=a.id).update(created_at=timezone.now() - timedelta(days=seen_days_ago))
        return user

    def campaign(self, status=MailCampaign.APPROVED, **kw):
        return MailCampaign.objects.create(month=self.month, status=status, approved_at=timezone.now(), **kw)

    def run_job(self, now=MID_MONTH, **kw):
        out = StringIO()
        with mock.patch("reco.management.commands.monthly_email.timezone.now", return_value=now):
            call_command("monthly_email", stdout=out, **kw)
        return out.getvalue()

    # ---------- who ----------

    def test_only_people_who_said_yes_the_active_ones_first(self):
        for i in range(6):
            self.make(f"Movie {i}")
        self.person("Quiet", seen_days_ago=90)
        self.person("New")
        self.person("Active", seen_days_ago=2)
        self.person("No", yes=False, seen_days_ago=1)
        gone = self.person("Gone", seen_days_ago=1)
        User.objects.filter(id=gone.id).update(is_active=False)
        self.assertEqual([(u.name, s) for u, s in campaigns.recipients(self.campaign())],
                         [("Active", "active"), ("New", "new"), ("Quiet", "quiet")])

    def test_one_email_each_a_day_s_worth_at_a_time(self):
        for i in range(6):
            self.make(f"Movie {i}")
        for i in range(5):
            self.person(f"P{i}")
        c = self.campaign()
        with override_settings(CAMPAIGN_DAILY_LIMIT=3):
            self.assertEqual(campaigns.send_batch(c)["sent"], 3)
            self.assertEqual(campaigns.send_batch(c)["sent"], 0)  # the same day
            self.assertEqual(len(mail.outbox), 3)
            MailSend.objects.update(sent_at=timezone.now() - timedelta(days=1))
            result = campaigns.send_batch(c)
        self.assertEqual((result["sent"], result["left"]), (2, 0))
        self.assertEqual(len({m.to[0] for m in mail.outbox}), 5)

    def test_everybody_every_month_even_without_a_click(self):
        film = self.make("Movie")
        user = self.person("Silent", seen_days_ago=300)
        for n in range(4):
            old = MailCampaign.objects.create(month=f"2020-0{n + 1}-01", status="done")
            MailSend.objects.create(campaign=old, user=user, segment="quiet", variant="month", language="en", status="sent",
                                    titles=[film.id], sent_at=timezone.now() - timedelta(days=30 * (n + 1)))
        # the only title there is was in every email: sent again rather than no email
        self.assertEqual(campaigns.send_batch(self.campaign())["sent"], 1)

    # ---------- what ----------

    def test_picks_follow_the_taste_and_skip_what_they_know(self):
        liked = self.make("Liked", vector=[1, 0])
        seen = self.make("Seen", vector=[1, -0.1])
        self.make("Adults only", vector=[1, 0], maturity=4)
        close = self.make("Close", vector=[0.98, 0.1])
        far = self.make("Far", "Romance", vector=[0, 1])
        user = self.person("Ana")
        p = user.profile_set.get()
        TitleRating.objects.create(profile=p, title=liked, value=1)
        WatchEvent.objects.create(profile=p, title=seen, watched_on=timezone.localdate(), watched_at=timezone.now())
        picks = campaigns.pick_titles(user, p, "active")
        self.assertEqual([x["title"] for x in picks], [close, far])
        self.assertEqual(picks[0]["because"], liked)
        # in an email already: not a second time
        MailSend.objects.create(campaign=self.campaign(), user=user, segment="active", variant="month", language="en",
                                titles=[close.id], sent_at=timezone.now())
        self.assertEqual([x["title"] for x in campaigns.pick_titles(user, p, "active")], [far])

    def test_kids_profile_stays_at_pg(self):
        self.make("Grown-ups", maturity=3)
        kids = self.make("Kids", "Family", maturity=1)
        user = self.person("Kid", is_kids=True)
        self.assertEqual([x["title"] for x in campaigns.pick_titles(user, campaigns.profile_for(user), "new")], [kids])
        # a grown-up's profile on the account: that one, even unused
        Profile.objects.create(user=user, name="Mum", language_preference="en")
        self.assertEqual(campaigns.profile_for(user).name, "Mum")

    def test_the_email_in_their_language_with_links_that_work(self):
        liked = self.make("Heat")
        film = self.make("The Godfather")
        TitleTranslation.objects.create(title=film, language="fr", name="Le Parrain & fils", overview="")
        user = self.person("Léa", lang="fr", seen_days_ago=1, title=liked)
        TitleRating.objects.create(profile=user.profile_set.get(), title=liked, value=1)
        with override_settings(CAMPAIGN_POSTAL_ADDRESS="1 rue Test, Montréal"):
            campaigns.send_batch(self.campaign())
        m, send = mail.outbox[0], MailSend.objects.get()
        html = m.alternatives[0][0]
        self.assertEqual(m.subject, "Le Parrain & fils et d'autres titres choisis pour vous")
        self.assertEqual(m.from_email, "Taurus <news@example.test>")
        self.assertIn("Parce que vous avez aimé Heat", html)
        self.assertIn("Le Parrain &amp; fils", html)
        self.assertIn("Le Parrain & fils", m.body)
        for text in (html, m.body):
            self.assertIn(f"https://site.test/api/mail/go/{send.token}/1/", text)
            self.assertIn(f"https://site.test/unsubscribe/{send.token}", text)
            self.assertIn("1 rue Test, Montréal", text)
        self.assertIn("/t/p/w185/x.jpg", html)
        self.assertEqual(m.extra_headers["List-Unsubscribe"], f"<https://site.test/api/mail/unsubscribe/{send.token}/>")
        self.assertEqual(m.extra_headers["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click")

    def test_every_language_renders(self):
        film = self.make("Heat")
        c = self.campaign()
        subjects = set()
        for lang in ("en", "fr", "es", "de", "it", "ja", "zh", "hi", "pt", "ru", "bn", "ar", "ur"):
            user = User(email="x@example.test", name="Sam")
            for segment in ("active", "quiet", "new"):
                for variant in ("title", "month"):
                    subject, text, html, _ = campaigns.build_email(
                        c, user, segment, variant, [{"title": film, "because": film}], lang, "tok")
                    self.assertNotIn("%(", subject + text + html)
                    if variant == "title":
                        self.assertIn("Heat", subject)
            self.assertIn(f'dir="{"rtl" if lang in ("ar", "ur") else "ltr"}"', html)
            subjects.add(subject)
        self.assertEqual(len(subjects), 13)

    # ---------- the links ----------

    def test_links_count_the_click_and_unsubscribe(self):
        self.make("Movie")
        user = self.person("Ana")
        campaigns.send_batch(self.campaign())
        send, client = MailSend.objects.get(), APIClient()
        go = f"/api/mail/go/{send.token}"
        client.head(f"{go}/1/")
        send.refresh_from_db()
        self.assertIsNone(send.clicked_at)
        self.assertEqual(client.get(f"{go}/1/").url, f"https://site.test/movies/{send.titles[0]}")
        self.assertEqual(client.get(f"{go}/0/").url, "https://site.test/taste")  # never watched: choose what I like
        self.assertEqual(client.get("/api/mail/go/nope/1/").url, "https://site.test/")
        send.refresh_from_db()
        self.assertIsNotNone(send.clicked_at)

        url = f"/api/mail/unsubscribe/{send.token}/"
        client.credentials(HTTP_AUTHORIZATION="Bearer expired")  # an old session must not refuse it
        self.assertEqual(client.get(url).json(), {"subscribed": True})  # opening it changes nothing
        # Gmail's own button: a form, no cookie, no sign-in
        res = client.post(url, "List-Unsubscribe=One-Click", content_type="application/x-www-form-urlencoded")
        self.assertEqual(res.json(), {"subscribed": False})
        user.refresh_from_db()
        self.assertFalse(user.monthly_email)
        self.assertIsNotNone(user.monthly_email_changed_at)
        self.assertEqual(campaigns.recipients(), [])
        self.assertEqual(client.post(url, {"subscribe": True}, format="json").json(), {"subscribed": True})
        self.assertEqual(client.post("/api/mail/unsubscribe/nope/").status_code, 404)

    def test_the_choice_at_sign_up_and_on_the_account_page(self):
        client = APIClient()
        data = {"name": "Ana", "email": "ana@example.test", "password": "a-Long-pass-42"}
        self.assertEqual(client.post("/api/users/register/", data, format="json").status_code, 201)
        self.assertFalse(User.objects.get().monthly_email)  # not asked for: off
        client.post("/api/users/register/", {**data, "email": "bo@example.test", "monthly_email": True}, format="json")
        bo = User.objects.get(email="bo@example.test")
        self.assertTrue(bo.monthly_email)
        self.assertIsNotNone(bo.monthly_email_changed_at)
        client.force_authenticate(bo)
        res = client.patch(f"/api/users/{bo.id}/", {"monthly_email": False, "monthly_email_changed_at": None}, format="json")
        self.assertEqual(res.status_code, 200)
        before = bo.monthly_email_changed_at
        bo.refresh_from_db()
        self.assertFalse(bo.monthly_email)
        self.assertGreater(bo.monthly_email_changed_at, before)

    # ---------- nothing leaves by mistake ----------

    def test_the_month_runs_by_itself(self):
        self.make("Movie")
        self.person("Ana")
        boss = self.person("Boss", yes=False)
        User.objects.filter(id=boss.id).update(is_staff=True)
        self.run_job(now=MID_MONTH.replace(day=1))
        self.assertFalse(MailCampaign.objects.exists())  # from the 2nd
        self.run_job()
        self.run_job()  # the same day again: no second round of tests, nothing sent yet
        self.assertEqual([m.to for m in mail.outbox], [["boss@example.test"]] * 4)  # 3 versions + "starts tomorrow"
        self.assertIn("CAMPAIGN_POSTAL_ADDRESS", mail.outbox[3].body)
        self.assertFalse(MailSend.objects.exists())
        self.assertNotIn("/api/mail/go/", mail.outbox[0].body)

        # the next day, nobody did anything: it's sent, then it's done; the results a week later
        self.run_job(now=MID_MONTH + timedelta(days=1))
        self.assertEqual(mail.outbox[4].to, ["ana@example.test"])
        c = MailCampaign.objects.get()
        self.assertEqual((c.status, c.approved_by), ("done", None))
        self.run_job(now=MID_MONTH + timedelta(days=2))
        self.assertEqual(len(mail.outbox), 5)
        MailCampaign.objects.update(finished_at=MID_MONTH - timedelta(days=8))
        self.run_job()
        self.run_job()
        self.assertEqual(len(mail.outbox), 6)
        self.assertIn("All: 1 sent, 0 clicked", mail.outbox[5].body)

    def test_next_month_runs_even_after_a_paused_one(self):
        self.make("Movie")
        self.person("Ana")
        MailCampaign.objects.create(month="2020-01-01", status="paused", pause_reason="spam")
        self.run_job()
        self.run_job(now=MID_MONTH + timedelta(days=1))  # no staff account either: still sent
        self.assertEqual([m.to for m in mail.outbox], [["ana@example.test"]])

    def test_a_month_paused_before_it_starts_is_not_sent(self):
        self.make("Movie")
        self.person("Ana")
        c = MailCampaign.objects.create(month=self.month, tested_at=MID_MONTH)
        admin, request = site._registry[MailCampaign], mock.Mock(user="Boss")
        with mock.patch.object(admin, "message_user"):
            admin.pause(request, MailCampaign.objects.all())
            self.run_job(now=MID_MONTH + timedelta(days=1))
            self.assertEqual(mail.outbox, [])
            admin.resume(request, MailCampaign.objects.all())
        c.refresh_from_db()
        self.assertIsNotNone(c.approved_at)
        self.run_job(now=MID_MONTH + timedelta(days=2))
        self.assertEqual(len(mail.outbox), 1)

    def test_an_old_draft_expires(self):
        old = MailCampaign.objects.create(month="2020-01-01")
        self.run_job()
        old.refresh_from_db()
        self.assertEqual(old.status, "expired")

    @override_settings(EMAIL_BACKEND=SMTP, BREVO_SMTP_USER="", BREVO_SMTP_PASSWORD="")
    def test_without_brevo_settings_nothing_is_sent(self):
        # never through EMAIL_HOST, the account of the password resets
        self.make("Movie")
        self.person("Ana")
        self.campaign()
        with mock.patch("smtplib.SMTP") as smtp, self.assertRaisesMessage(CommandError, "BREVO_SMTP_USER"):
            self.run_job()
        smtp.assert_not_called()
        self.assertFalse(MailSend.objects.exists())

    def test_brevo_says_no(self):
        self.make("Movie")
        for i in range(3):
            self.person(f"P{i}")
        c = self.campaign()
        # this address doesn't exist: noted, the others go on
        real, calls = EmailBackend.send_messages, []

        def refuse_first(backend, messages):
            calls.append(messages[0].to[0])
            if len(calls) == 1:
                raise smtplib.SMTPRecipientsRefused({calls[0]: (550, b"no such user")})
            return real(backend, messages)

        with mock.patch.object(EmailBackend, "send_messages", refuse_first):
            result = campaigns.send_batch(c)
        self.assertEqual((result["sent"], result["failed"], result["left"]), (2, 1, 0))
        self.assertEqual(MailSend.objects.get(status="failed").error, "550 no such user")

        # the daily limit: stop, and the same person is first tomorrow
        MailSend.objects.all().delete()
        with mock.patch.object(EmailBackend, "send_messages", side_effect=smtplib.SMTPDataError(451, b"daily limit reached")):
            result = campaigns.send_batch(c)
        self.assertIn("daily limit", result["stopped"])
        self.assertFalse(MailSend.objects.exists())

    def test_a_crash_never_sends_twice(self):
        self.make("Movie")
        self.person("Ana")
        c = self.campaign()
        with mock.patch.object(EmailBackend, "send_messages", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            campaigns.send_batch(c)
        self.assertEqual(MailSend.objects.get().status, "sending")
        self.assertEqual(campaigns.send_batch(c)["sent"], 0)

    def test_it_stops_by_itself(self):
        c = self.campaign()
        users = User.objects.bulk_create([User(email=f"u{i}@example.test", name="U") for i in range(120)])
        MailSend.objects.bulk_create([
            MailSend(campaign=c, user=u, segment="active", variant="month", language="en", status="sent", sent_at=timezone.now())
            for u in users
        ])
        self.assertEqual(campaigns.stop_reason(c), "")
        self.assertIn("spam", campaigns.stop_reason(c, {"requests": 120, "hardBounces": 1, "spamReports": 1}))
        self.assertIn("bounces", campaigns.stop_reason(c, {"requests": 120, "hardBounces": 7}))
        ids = list(c.sends.values_list("id", flat=True)[:7])
        MailSend.objects.filter(id__in=ids).update(unsubscribed_at=timezone.now())
        boss = self.person("Boss", yes=False)
        User.objects.filter(id=boss.id).update(is_staff=True)
        self.person("Ana")
        self.make("Movie")
        self.run_job()
        c.refresh_from_db()
        self.assertEqual(c.status, "paused")
        self.assertIn("unsubscribed", c.pause_reason)
        self.assertNotIn(["ana@example.test"], [m.to for m in mail.outbox])
        # someone looked and goes on: judged on what follows
        with mock.patch.object(site._registry[MailCampaign], "message_user"):
            site._registry[MailCampaign].resume(mock.Mock(user=boss), MailCampaign.objects.all())
        c.refresh_from_db()
        self.assertEqual(campaigns.stop_reason(c), "")

    @override_settings(BREVO_API_KEY="xkeysib-test")
    def test_brevo_statistics_are_this_campaign_s(self):
        c = self.campaign()
        with mock.patch("reco.campaigns.requests.get") as get:
            get.return_value.json.return_value = {"requests": 5}
            self.assertEqual(campaigns.brevo_report(c), {"requests": 5})
            self.assertEqual(get.call_args.kwargs["params"]["tag"], c.tag)
            get.side_effect = campaigns.requests.ConnectionError
            self.assertIsNone(campaigns.brevo_report(c))  # no answer: the emails go on

    def test_the_better_subject_wins_only_when_it_s_clear(self):
        c = self.campaign()
        users = User.objects.bulk_create([User(email=f"u{i}@example.test", name="U") for i in range(240)])
        MailSend.objects.bulk_create([
            MailSend(campaign=c, user=u, segment="active", variant=("title", "month")[i % 2], language="en", status="sent",
                     sent_at=timezone.now(), clicked_at=timezone.now() if i % 2 == 0 and i < 10 else None)
            for i, u in enumerate(users)
        ])
        self.assertEqual(campaigns.winning_variant(c), "title")  # 5 clicks to 0
        MailSend.objects.filter(user__in=users[1:6:2]).update(clicked_at=timezone.now())
        self.assertIsNone(campaigns.winning_variant(c))  # 5 to 3
