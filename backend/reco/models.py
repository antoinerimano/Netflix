import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone
from users.models import Title, Profile


class TitleEmbedding(models.Model):
    title = models.OneToOneField(Title, on_delete=models.CASCADE, related_name="embedding")
    dim = models.IntegerField(default=0)
    vector = models.JSONField(default=list)  # legacy
    vector_blob = models.BinaryField(null=True, blank=True)  # ✅ new (float32 bytes)
    model_name = models.CharField(max_length=64, default="all-MiniLM-L6-v2")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["model_name", "title"]),
        ]  

class TitleSimilar(models.Model):
    title = models.ForeignKey(Title, on_delete=models.CASCADE, related_name="similar_out")
    similar = models.ForeignKey(Title, on_delete=models.CASCADE, related_name="similar_in")
    score = models.FloatField(default=0.0)
    model_name = models.CharField(max_length=64, default="all-MiniLM-L6-v2")

    class Meta:
        unique_together = [("title", "similar", "model_name")]
        indexes = [
            models.Index(fields=["model_name", "title", "-score"]),
            models.Index(fields=["model_name", "similar"]),
        ]
        

class TitleImpression(models.Model):
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE)
    title = models.ForeignKey(Title, on_delete=models.CASCADE)

    row_type = models.CharField(max_length=64, blank=True, default="")
    position = models.IntegerField(default=0)
    session_id = models.CharField(max_length=64, db_index=True)

    country = models.CharField(max_length=8, blank=True, default="")  # CA / QC etc
    device = models.CharField(max_length=16, blank=True, default="")  # tv/mobile/desktop

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["profile", "-created_at"]),
            models.Index(fields=["title", "-created_at"]),
            models.Index(fields=["session_id", "-created_at"]),
        ]


class TitleAction(models.Model):
    ACTIONS = [
        ("click", "click"),
        ("outbound", "outbound"),            # label principal
        ("like", "like"),
        ("dislike", "dislike"),
        ("add_to_list", "add_to_list"),
        ("not_interested", "not_interested"),
        ("search_click", "search_click"),
        ("watched", "watched"),              # seen elsewhere: imported from Letterboxd / IMDb (reco/imports.py)
    ]

    profile = models.ForeignKey(Profile, on_delete=models.CASCADE)
    title = models.ForeignKey(Title, on_delete=models.CASCADE)

    action = models.CharField(max_length=32, choices=ACTIONS)
    session_id = models.CharField(max_length=64, db_index=True)

    provider = models.CharField(max_length=255, blank=True, default="")  # link1/link2/link3/trailer
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["profile", "-created_at"]),
            models.Index(fields=["profile", "title"]),
            models.Index(fields=["profile", "action", "-created_at"]),
            models.Index(fields=["title", "action", "-created_at"]),
            models.Index(fields=["session_id", "action", "-created_at"]),
        ]


class EditorialCollection(models.Model):
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True)
    country = models.CharField(max_length=8, blank=True, default="")
    language = models.CharField(max_length=8, blank=True, default="")
    active = models.BooleanField(default=True)
    titles = models.ManyToManyField(Title, related_name="editorial_collections")
    created_at = models.DateTimeField(auto_now_add=True)


class RecoModelArtifact(models.Model):
    name = models.CharField(max_length=64, unique=True, default="lgbm_ranker_v1")
    model_blob = models.BinaryField()
    feature_schema = models.JSONField(default=dict)  # {feature_name: idx}
    trained_at = models.DateTimeField(auto_now_add=True)
    notes = models.CharField(max_length=255, blank=True, default="")

class RecoHomeSnapshot(models.Model):
    profile = models.OneToOneField(Profile, on_delete=models.CASCADE, related_name="home_snapshot")

    algo_version = models.CharField(max_length=32, default="home_v1", db_index=True)
    payload = models.JSONField(default=dict)  # {"rows":[...]} comme aujourd'hui

    built_at = models.DateTimeField(auto_now=True)
    expires_at = models.DateTimeField(db_index=True)

    # optionnel: pour debug
    last_error = models.TextField(blank=True, default="")

    class Meta:
        indexes = [
            models.Index(fields=["algo_version", "expires_at"]),
        ]

    def is_valid(self, now=None):
        now = now or timezone.now()
        return bool(self.payload) and self.expires_at and self.expires_at > now

class WatchProgress(models.Model):
    """
    Last thing a profile opened on the watch page, per title: feeds "Continue watching".
    TV: season/episode of the last episode opened. Movie: season/episode stay empty.
    """
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="watch_progress")
    title = models.ForeignKey(Title, on_delete=models.CASCADE)
    season_number = models.PositiveIntegerField(null=True, blank=True)
    episode_number = models.PositiveIntegerField(null=True, blank=True)
    # where playback is, when the player reports it (videasy / cinesrc); null = unknown
    position_seconds = models.PositiveIntegerField(null=True, blank=True)
    duration_seconds = models.PositiveIntegerField(null=True, blank=True)
    hidden = models.BooleanField(default=False)  # removed from the row by the user, or finished
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["profile", "title"], name="uniq_watch_progress_profile_title"),
        ]
        indexes = [
            models.Index(fields=["profile", "hidden", "-updated_at"]),
        ]


class WatchEvent(models.Model):
    """
    Watch history (reco/history.py): this profile watched this movie / episode on this day.
    One row per title + episode + day (watching again the same day updates it). season 0 /
    episode 0: a movie, or a show whose episode isn't known (history from before this table).
    """
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="watch_events")
    title = models.ForeignKey(Title, on_delete=models.CASCADE)
    season_number = models.PositiveIntegerField(default=0)
    episode_number = models.PositiveIntegerField(default=0)
    watched_on = models.DateField()
    watched_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["profile", "title", "season_number", "episode_number", "watched_on"], name="uniq_watch_event_day"
            ),
        ]
        indexes = [
            models.Index(fields=["profile", "-watched_at"]),
        ]


class UserList(models.Model):
    """
    A named list a profile makes ("Best heist movies"), next to My List (reco/lists.py). Private
    until shared: then anyone with /l/<share_id> can see it (and search engines).
    """
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="lists")
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=300, blank=True, default="")
    share_id = models.CharField(max_length=12, unique=True)  # the public address: /l/<share_id>
    is_public = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["profile", "-updated_at"])]


class UserListItem(models.Model):
    user_list = models.ForeignKey(UserList, on_delete=models.CASCADE, related_name="items")
    title = models.ForeignKey(Title, on_delete=models.CASCADE)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user_list", "title"], name="uniq_user_list_title")]
        indexes = [models.Index(fields=["user_list", "added_at"])]


class MyListItem(models.Model):
    """A title in a profile's "My List"."""
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="my_list")
    title = models.ForeignKey(Title, on_delete=models.CASCADE)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["profile", "title"], name="uniq_my_list_profile_title"),
        ]
        indexes = [
            models.Index(fields=["profile", "-added_at"]),
        ]


class TitleRating(models.Model):
    """A profile's current thumb on a title (TitleAction keeps the history of clicks)."""
    LIKE, DISLIKE = 1, -1

    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="ratings")
    title = models.ForeignKey(Title, on_delete=models.CASCADE)
    value = models.SmallIntegerField(choices=[(LIKE, "like"), (DISLIKE, "dislike")])
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["profile", "title"], name="uniq_rating_profile_title"),
        ]
        indexes = [
            models.Index(fields=["profile", "value", "-updated_at"]),
        ]


class PlaybackOutcome(models.Model):
    """
    Did a source play for this profile/title? worked = the player reported playback or the
    viewer stayed on it; not worked = left it quickly without playback, or it never loaded.
    Feeds "open the source that worked last" and the providers' success rates.
    """
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="playback_outcomes")
    title = models.ForeignKey(Title, on_delete=models.CASCADE)
    provider_key = models.CharField(max_length=40)
    worked = models.BooleanField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["profile", "title", "-created_at"]),
            models.Index(fields=["profile", "worked", "-created_at"]),
            models.Index(fields=["created_at", "provider_key"]),
        ]


class ShowFollow(models.Model):
    """A profile asked to be told when this show gets a new episode ("Notify me")."""
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="follows")
    title = models.ForeignKey(Title, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["profile", "title"], name="uniq_follow_profile_title"),
        ]


class Notification(models.Model):
    """New episode of a followed show, for one profile (bell in the navbar + email)."""
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="notifications")
    title = models.ForeignKey(Title, on_delete=models.CASCADE)
    season_number = models.PositiveIntegerField()
    episode_number = models.PositiveIntegerField()
    air_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)
    emailed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["profile", "title", "season_number", "episode_number"], name="uniq_notification_episode"
            ),
        ]
        indexes = [
            models.Index(fields=["profile", "-created_at"]),
            models.Index(fields=["emailed_at"]),
        ]


# ---------- Site visitors (reco/visits.py, the admin dashboard's Visitors panel) ----------
# No cookie and no IP address: a browser is a random id the app keeps in its own storage,
# pages are stored as their route ("/movies/:id"), never with ids, tokens or searches.

class Visitor(models.Model):
    """One browser. Unique visitors = distinct ids; live = seen in the last few minutes."""
    id = models.CharField(primary_key=True, max_length=36)
    user = models.ForeignKey("users.User", null=True, blank=True, on_delete=models.SET_NULL)  # last signed in as
    first_seen = models.DateTimeField(db_index=True)
    last_seen = models.DateTimeField(db_index=True)
    last_route = models.CharField(max_length=128, blank=True, default="")
    device = models.CharField(max_length=16, blank=True, default="")      # desktop / mobile / tablet / tv
    source = models.CharField(max_length=128, blank=True, default="")     # the site that first sent them
    pageviews = models.PositiveIntegerField(default=0)


class PageView(models.Model):
    visitor = models.ForeignKey(Visitor, on_delete=models.CASCADE, related_name="views")
    signed_in = models.BooleanField(default=False)
    session_id = models.CharField(max_length=64, blank=True, default="")  # a visit: 30 min without activity ends it
    route = models.CharField(max_length=128)
    source = models.CharField(max_length=128, blank=True, default="")     # another site's link, "" = direct / inside the app
    device = models.CharField(max_length=16, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        indexes = [models.Index(fields=["visitor", "created_at"])]


# ---------- AI title tags (reco/tags.py, manage.py tag_titles) ----------
# Mood, themes, pacing and content notes written by Claude from a title's TMDB data, once per title
# (again only when that data changes). Used by "What to watch?" (moods) and build_embeddings (all).

class TitleTags(models.Model):
    title = models.OneToOneField(Title, on_delete=models.CASCADE, primary_key=True, related_name="tags")
    moods = models.CharField(max_length=255, blank=True, default="")          # ",funny,feelgood," ("" = none / refused)
    themes = models.JSONField(default=list, blank=True)                        # ["found family", "heist", ...]
    pacing = models.CharField(max_length=8, blank=True, default="")            # slow / medium / fast
    content_notes = models.CharField(max_length=255, blank=True, default="")   # ",violence,gore,"
    source_hash = models.CharField(max_length=16, blank=True, default="")      # what was sent: retag when it changes
    model_name = models.CharField(max_length=64, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    def mood_list(self):
        return [m for m in self.moods.split(",") if m]

    def note_list(self):
        return [n for n in self.content_notes.split(",") if n]


class TagBatch(models.Model):
    """A Message Batch sent to Claude: collected by a later tag_titles run (they take up to 24 h)."""
    batch_id = models.CharField(max_length=64, unique=True)
    model_name = models.CharField(max_length=64)
    hashes = models.JSONField(default=dict)          # {"<title id>": "<source hash>"} as sent
    created_at = models.DateTimeField(auto_now_add=True)
    collected_at = models.DateTimeField(null=True, blank=True)
    summary = models.CharField(max_length=255, blank=True, default="")


# ---------- "Catch me up" (reco/recap.py) ----------

class ShowRecap(models.Model):
    """A recap of a show up to (not including) season / episode, in one language: written by Claude
    once, then shown to every profile at that point."""
    title = models.ForeignKey(Title, on_delete=models.CASCADE, related_name="recaps")
    season = models.PositiveIntegerField()
    episode = models.PositiveIntegerField()
    language = models.CharField(max_length=8)
    text = models.TextField()
    model_name = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["title", "season", "episode", "language"], name="uniq_show_recap"),
        ]


# ---------- AI spending (reco/ai_budget.py) ----------

class AiUsage(models.Model):
    """One Claude call (or one collected batch): what it cost, for the US$5 a month budget."""
    feature = models.CharField(max_length=32, db_index=True)   # recap / tags / tags_setup / ...
    profile = models.ForeignKey(Profile, null=True, blank=True, on_delete=models.SET_NULL)  # who triggered it
    model_name = models.CharField(max_length=64, blank=True, default="")
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    cost_usd = models.FloatField(default=0.0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        indexes = [models.Index(fields=["feature", "created_at"])]


class PlaybackReport(models.Model):
    """
    "Playback problem?" on the watch page (ROADMAP 9.8): a viewer says what's wrong with a source
    on a title (or episode). Shown on the admin dashboard; export_providers hands the open ones to
    the provider scout, which re-checks those sources first that night and plays the reported
    title; import_providers writes its result here (checked_at / check_result).
    """
    NOT_PLAYING, WRONG_TITLE, NO_SOUND, OUT_OF_SYNC, NO_SUBTITLES = (
        "not_playing", "wrong_title", "no_sound", "out_of_sync", "no_subtitles")
    PROBLEMS = [
        (NOT_PLAYING, "Doesn't play"),
        (WRONG_TITLE, "Wrong film / episode"),
        (NO_SOUND, "No sound"),
        (OUT_OF_SYNC, "Sound out of sync"),
        (NO_SUBTITLES, "No subtitles"),
    ]

    profile = models.ForeignKey(Profile, null=True, blank=True, on_delete=models.SET_NULL)  # empty: signed out
    title = models.ForeignKey(Title, on_delete=models.CASCADE)
    season_number = models.PositiveSmallIntegerField(null=True, blank=True)
    episode_number = models.PositiveSmallIntegerField(null=True, blank=True)
    provider_key = models.CharField(max_length=40)
    problem = models.CharField(max_length=20, choices=PROBLEMS)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    # the provider scout's re-check (import_providers)
    checked_at = models.DateTimeField(null=True, blank=True)
    check_result = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        indexes = [models.Index(fields=["provider_key", "-created_at"])]


# ---------- The monthly email (reco/campaigns.py, ROADMAP 9.14) ----------

class MailCampaign(models.Model):
    """One month's email. Starts by itself the day after its tests, unless paused in the admin."""
    DRAFT, APPROVED, PAUSED, DONE, EXPIRED = "draft", "approved", "paused", "done", "expired"
    STATUSES = [
        (DRAFT, "Starts the day after its tests"), (APPROVED, "Sending"), (PAUSED, "Paused"),
        (DONE, "Done"), (EXPIRED, "Not sent"),
    ]

    month = models.DateField(unique=True)  # its first day
    status = models.CharField(max_length=10, choices=STATUSES, default=DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    tested_at = models.DateTimeField(null=True, blank=True)  # the tests went to staff
    approved_at = models.DateTimeField(null=True, blank=True)  # when it started
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)  # empty: by itself
    pause_reason = models.CharField(max_length=300, blank=True, default="")
    resumed_at = models.DateTimeField(null=True, blank=True)  # after a pause: judged on what follows
    finished_at = models.DateTimeField(null=True, blank=True)
    reported_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.month:%B %Y}"

    @property
    def tag(self):
        return f"monthly-{self.month:%Y-%m}"


def mail_token():
    return secrets.token_urlsafe(24)


class MailSend(models.Model):
    """The month's email to one account: what it got, and what it did with it."""
    SENDING, SENT, FAILED = "sending", "sent", "failed"
    STATUSES = [(SENDING, "Sending"), (SENT, "Sent"), (FAILED, "Refused")]
    ACTIVE, QUIET, NEW = "active", "quiet", "new"
    SEGMENTS = [(ACTIVE, "Active"), (QUIET, "Away for a while"), (NEW, "Never watched")]
    TITLES, MONTH = "title", "month"
    VARIANTS = [(TITLES, "a title's name"), (MONTH, "the month")]

    campaign = models.ForeignKey(MailCampaign, on_delete=models.CASCADE, related_name="sends")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mail_sends")
    token = models.CharField(max_length=40, unique=True, default=mail_token)  # its links
    status = models.CharField(max_length=10, choices=STATUSES, default=SENDING)
    segment = models.CharField(max_length=10, choices=SEGMENTS)
    variant = models.CharField(max_length=10, choices=VARIANTS)  # what the subject says
    language = models.CharField(max_length=10)
    titles = models.JSONField(default=list)  # title ids, in the email's order
    sent_at = models.DateTimeField(db_index=True)
    clicked_at = models.DateTimeField(null=True, blank=True)
    unsubscribed_at = models.DateTimeField(null=True, blank=True)
    error = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["campaign", "user"], name="uniq_mail_campaign_user")]
