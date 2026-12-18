from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
import uuid

from django.utils import timezone


class UserManager(BaseUserManager):
    def create_user(self, email, name, password=None, **extra_fields):
        if not email:
            raise ValueError('The Email field must be set')
        email = self.normalize_email(email)
        user = self.model(email=email, name=name, **extra_fields)
        user.set_password(password)  # This will hash the password
        user.save(using=self._db)
        return user

    def create_superuser(self, email, name, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')

        return self.create_user(email, name, password, **extra_fields)

class User(AbstractBaseUser, PermissionsMixin):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)  # UUID as primary key
    name = models.CharField(max_length=255)
    email = models.EmailField(unique=True)
    password = models.CharField(max_length=255)  # Django expects a 'password' field for authentication
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    stripe_customer_id = models.CharField(max_length=255, blank=True, null=True)
    # the monthly email (reco/campaigns.py): off unless the person ticked it at sign-up. The accounts made
    # before it existed were turned on (migration 0034), with no date.
    monthly_email = models.BooleanField(default=False)
    monthly_email_changed_at = models.DateTimeField(null=True, blank=True)  # when they said yes or no

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['name']  # Fields required when using createsuperuser

    def __str__(self):
        return self.email

    def set_monthly_email(self, on):
        if self.monthly_email != on:
            self.monthly_email, self.monthly_email_changed_at = on, timezone.now()
            self.save(update_fields=["monthly_email", "monthly_email_changed_at"])

class Subscription(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    plan_id = models.CharField(max_length=100)
    plan_type = models.CharField(max_length=50)
    start_date = models.DateTimeField(auto_now_add=True)
    renewal_date = models.DateTimeField(null=True, blank=True)  # Allow null values
    status = models.CharField(max_length=50)
    is_trial = models.BooleanField(default=False)

class Profile(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    name = models.CharField(max_length=255)
    age_restriction = models.CharField(max_length=10, default="NC-17")  # G/PG/PG-13/R/NC-17 (= no limit)
    is_kids = models.BooleanField(default=False)  # Kids profile: capped at PG (users/maturity.py)
    avatar_url = models.CharField(max_length=255, blank=True, null=True)
    language_preference = models.CharField(max_length=10)
    # "Pause watch history" (reco/history.py): nothing about what this profile watches is saved
    history_paused = models.BooleanField(default=False)
    # "Appearance" page: {"font", "accent", "background"} ids chosen by the profile (frontend
    # design/theme.js); missing keys = the default look. Follows the profile on every device.
    appearance = models.JSONField(default=dict, blank=True)
    # "Play next episode automatically" (watch page, ROADMAP 9.3): at an episode's end the next one
    # starts after a 10 s countdown; off = the card waits for Play now.
    autoplay_next = models.BooleanField(default=True)

class PaymentHistory(models.Model):
    id = models.CharField(max_length=255, primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    date = models.DateTimeField()
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=10)
    plan_type = models.CharField(max_length=50)
    transaction_id = models.CharField(max_length=255)
    status = models.CharField(max_length=50)

# ============ Unified Title + TV structure ============

class Title(models.Model):
    MOVIE = "movie"
    TV = "tv"
    TITLE_TYPES = [(MOVIE, "Movie"), (TV, "TV")]

    id = models.AutoField(primary_key=True)

    # unified type
    type = models.CharField(max_length=10, choices=TITLE_TYPES, default=MOVIE, db_index=True)

    # external IDs
    imdb_code = models.CharField(max_length=20, unique=True, null=True, blank=True)
    tmdb_id = models.IntegerField(null=True, blank=True, db_index=True)

    # names
    title = models.CharField(max_length=255)                    # movies: title, tv: name
    original_title = models.CharField(max_length=255, blank=True, default="")
    original_language = models.CharField(max_length=8, blank=True, default="")

    # dates (movie vs tv)
    release_date = models.CharField(max_length=10, blank=True, default="")  # movie (yyyy-mm-dd)
    release_year = models.IntegerField(null=True, blank=True)               # convenience
    first_air_date = models.CharField(max_length=10, blank=True, default="")# tv (yyyy-mm-dd)

    # durations
    runtime_minutes = models.IntegerField(null=True, blank=True)            # movie; tv episodes have runtime on Episode

    # content
    description = models.TextField(blank=True, default="")
    tagline = models.CharField(max_length=255, blank=True, default="")
    status = models.CharField(max_length=64, blank=True, default="")        # e.g. Released/Ended/Returning

    # scores/popularity
    rating = models.CharField(max_length=10, blank=True, default="")
    vote_average = models.FloatField(null=True, blank=True)
    vote_count = models.IntegerField(null=True, blank=True)
    popularity = models.FloatField(null=True, blank=True)

    # artwork
    poster = models.URLField(blank=True, default="")
    landscape_image = models.URLField(blank=True, default="")

    # age rating from TMDB (users/maturity.py): e.g. "PG-13", "TV-MA", "GB 15"; "" = unrated
    certification = models.CharField(max_length=16, blank=True, default="")
    maturity = models.PositiveSmallIntegerField(null=True, blank=True, db_index=True)  # 0=G .. 4=NC-17
    rating_synced_at = models.DateTimeField(null=True, blank=True)  # when we last asked TMDB

    # playback: stream links are built from Provider templates, not stored here
    trailer_url = models.URLField(blank=True, default="")
    trailer_clip_url = models.URLField(blank=True, default="")
    # the clip was made from another video than trailer_url, because that one couldn't be used
    # (gone, blocked, not the title's): trailer_url's key at the time, "-" = TMDB had no trailer
    # (trailer-worker/, users/trailers.py clip_answers / shown_trailer_url)
    trailer_clip_for = models.CharField(max_length=16, blank=True, default="")

    # taxonomy / people
    genre = models.CharField(max_length=255, blank=True, default="")
    # users/models.py (dans class Title)
    primary_genre_norm = models.CharField(max_length=32, db_index=True, blank=True, default="")

    keywords = models.JSONField(default=list, blank=True)
    production_companies = models.JSONField(default=list, blank=True)
    production_countries = models.JSONField(default=list, blank=True)
    spoken_languages = models.JSONField(default=list, blank=True)
    belongs_to_collection = models.JSONField(null=True, blank=True)
    # TMDB collection id, kept in sync with belongs_to_collection by save(): indexed, so a
    # franchise's parts are one quick query (reco/collections.py)
    collection_id = models.IntegerField(null=True, blank=True, db_index=True)
    # when manage.py sync_tmdb_related last fetched TMDB's recommendations / similar / alternative
    # titles for it (null = never): refreshed every 60 days
    related_synced_at = models.DateTimeField(null=True, blank=True, db_index=True)
    # when manage.py clean_db --backfill-tmdb last read the title on TMDB (null = never): the
    # nightly run takes the titles never read or read more than --stale-days ago, so a run cut off
    # (deploy, --max-minutes) carries on where it stopped
    tmdb_checked_at = models.DateTimeField(null=True, blank=True, db_index=True)
    # when manage.py sync_tmdb_watch_providers last read on TMDB which streaming services (Netflix,
    # Prime Video...) offer it in each country (TitleOnService, null = never): refreshed every 30 days
    services_synced_at = models.DateTimeField(null=True, blank=True, db_index=True)
    # "anime" / "kdrama" / "": the Anime and K-drama sections (users/sections.py, ROADMAP 9.5),
    # worked out from genre / original language / countries / keywords on every save
    section = models.CharField(max_length=8, blank=True, default="", db_index=True)

    director = models.CharField(max_length=255, blank=True, default="")
    cast = models.JSONField(default=list, blank=True)

    class Meta:
        constraints = [
            # Allow same tmdb_id across different types, but prevent duplicates per type.
            models.UniqueConstraint(fields=["type", "tmdb_id"], name="uniq_title_type_tmdbid"),
        ]
        indexes = [
            models.Index(fields=["type", "popularity", "vote_average", "id"]),
            models.Index(fields=["type", "release_year"]),
            models.Index(fields=["title"]),
            models.Index(fields=["original_title"]),
        ]

    def __str__(self):
        return f"{self.title} [{self.type}]"

    @staticmethod
    def collection_id_of(bc):
        try:
            return int(bc.get("id")) if isinstance(bc, dict) and bc.get("id") else None
        except (TypeError, ValueError):
            return None

    def save(self, *args, **kwargs):
        from .sections import SOURCE_FIELDS, section_of

        self.collection_id = self.collection_id_of(self.belongs_to_collection)
        if not set(SOURCE_FIELDS) & self.get_deferred_fields():  # .only() rows: no extra queries
            self.section = section_of(self)
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "belongs_to_collection" in update_fields:
            kwargs["update_fields"] = update_fields = {*update_fields, "collection_id"}
        if update_fields is not None and set(update_fields) & set(SOURCE_FIELDS):
            kwargs["update_fields"] = {*update_fields, "section"}
        super().save(*args, **kwargs)


class TVShowExtras(models.Model):
    """ One-to-one extras for TV series-level info. """
    title = models.OneToOneField(Title, on_delete=models.CASCADE, primary_key=True, related_name="tv_extras")
    number_of_seasons = models.IntegerField(default=0)
    number_of_episodes = models.IntegerField(default=0)
    in_production = models.BooleanField(default=False)
    episode_run_time = models.JSONField(default=list, blank=True)  # TMDB returns list
    network_names = models.JSONField(default=list, blank=True)     # optional

    def __str__(self):
        return f"TV extras for {self.title_id}"


class Season(models.Model):
    tv = models.ForeignKey(Title, on_delete=models.CASCADE, related_name="seasons")  # tv.type must be 'tv'
    tmdb_id = models.IntegerField(db_index=True, null=True, blank=True)
    season_number = models.IntegerField()
    name = models.CharField(max_length=200, blank=True, default="")
    overview = models.TextField(blank=True, default="")
    air_date = models.CharField(max_length=10, blank=True, default="")
    poster = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        unique_together = [("tv", "season_number")]

    def __str__(self):
        return f"{self.tv.title} – S{self.season_number}"


# users/models.py  (only the Episode class shown)
class Episode(models.Model):
    season = models.ForeignKey(Season, on_delete=models.CASCADE, related_name="episodes")
    tmdb_id = models.IntegerField(db_index=True, null=True, blank=True)
    episode_number = models.IntegerField()
    name = models.CharField(max_length=300, blank=True, default="")
    overview = models.TextField(blank=True, default="")
    air_date = models.DateField(null=True, blank=True, db_index=True)
    still_path = models.CharField(max_length=300, blank=True, default="")
    vote_average = models.FloatField(null=True, blank=True)
    vote_count = models.IntegerField(null=True, blank=True)
    runtime = models.IntegerField(null=True, blank=True)

    imdb_code = models.CharField(max_length=20, blank=True, null=True)

    class Meta:
        unique_together = [("season", "episode_number")]



class Actor(models.Model):
    title = models.ForeignKey(Title, on_delete=models.CASCADE, related_name="actors", db_index=True)

    name = models.CharField(max_length=255)
    name_norm = models.CharField(max_length=255, db_index=True)

    tmdb_id = models.IntegerField(null=True, blank=True, db_index=True)
    profile_path = models.CharField(max_length=255, null=True, blank=True)

    character = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        indexes = [
            models.Index(fields=["name_norm"]),
            models.Index(fields=["tmdb_id"]),
            models.Index(fields=["title", "name_norm"]),
        ]
        constraints = [
        models.UniqueConstraint(fields=["title", "name_norm"], name="uniq_actor_per_title"),
        ]

    def __str__(self):
        return f"{self.name} (title={self.title_id})"



class TitleKeyword(models.Model):
    title = models.ForeignKey(Title, on_delete=models.CASCADE, related_name="keywords_rel")
    keyword_norm = models.CharField(max_length=120, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["title", "keyword_norm"], name="uniq_title_keyword"),
        ]
        indexes = [
            models.Index(fields=["keyword_norm", "title"]),
            models.Index(fields=["title"]),
        ]

    def __str__(self):
        return f"{self.title_id} kw {self.keyword_norm}"


class TranslationBatch(models.Model):
    """A Message Batch of overviews Claude translates where TMDB has none (manage.py
    translate_titles), collected by a later run."""
    batch_id = models.CharField(max_length=64, unique=True)
    model_name = models.CharField(max_length=64)
    targets = models.JSONField(default=dict)         # {"<custom id>": [title id, language]}
    created_at = models.DateTimeField(auto_now_add=True)
    collected_at = models.DateTimeField(null=True, blank=True)
    summary = models.CharField(max_length=255, blank=True, default="")


class TitleAltName(models.Model):
    """Another name of a title, from TMDB's alternative_titles (manage.py sync_tmdb_related): local
    release titles ("Die Hard" -> "Piège de cristal", "Stirb langsam"), so search finds them."""
    title = models.ForeignKey(Title, on_delete=models.CASCADE, related_name="alt_names")
    name = models.CharField(max_length=255)
    name_norm = models.CharField(max_length=255, db_index=True)  # users/search.py _name(): lowercase, no article
    country = models.CharField(max_length=2, blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["title", "name_norm"], name="uniq_title_alt_name"),
        ]

    def __str__(self):
        return f"{self.title_id} aka {self.name}"


class TitleCompany(models.Model):
    title = models.ForeignKey(Title, on_delete=models.CASCADE, related_name="companies_rel")
    company_norm = models.CharField(max_length=160, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["title", "company_norm"], name="uniq_title_company"),
        ]
        indexes = [
            models.Index(fields=["company_norm", "title"]),
            models.Index(fields=["title"]),
        ]

    def __str__(self):
        return f"{self.title_id} comp {self.company_norm}"


class TitleCountry(models.Model):
    title = models.ForeignKey(Title, on_delete=models.CASCADE, related_name="countries_rel")
    # si tu peux: ISO2 "US", "CA"... sinon remplace par country_norm max_length=80
    country_code = models.CharField(max_length=2, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["title", "country_code"], name="uniq_title_country"),
        ]
        indexes = [
            models.Index(fields=["country_code", "title"]),
            models.Index(fields=["title"]),
        ]

    def __str__(self):
        return f"{self.title_id} country {self.country_code}"


class TitleNetwork(models.Model):
    # tes networks sont dans TVShowExtras.network_names (JSONField) :contentReference[oaicite:1]{index=1}
    title = models.ForeignKey(Title, on_delete=models.CASCADE, related_name="networks_rel")
    network_norm = models.CharField(max_length=160, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["title", "network_norm"], name="uniq_title_network"),
        ]
        indexes = [
            models.Index(fields=["network_norm", "title"]),
            models.Index(fields=["title"]),
        ]

    def __str__(self):
        return f"{self.title_id} net {self.network_norm}"


class TitleOnService(models.Model):
    """A title in a streaming service's subscription in a country ("On Netflix" rows, the browse
    pages' service filter, ROADMAP 9.4). From TMDB's watch providers (JustWatch data, free),
    manage.py sync_tmdb_watch_providers; only the services of users/watch_services.py SERVICES."""
    title = models.ForeignKey(Title, on_delete=models.CASCADE, related_name="services_rel")
    country = models.CharField(max_length=2)        # ISO 3166-1, e.g. "FR"
    service = models.CharField(max_length=16)       # SERVICES key, e.g. "netflix"

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["title", "country", "service"], name="uniq_title_country_service"),
        ]
        indexes = [
            models.Index(fields=["country", "service", "title"]),
        ]

    def __str__(self):
        return f"{self.title_id} on {self.service} ({self.country})"


class TitleChartEntry(models.Model):
    """One place in TMDB's trending charts ("Top 10" home rows, ROADMAP 9.4): manage.py
    sync_tmdb_charts keeps the latest list of each chart, only titles in the catalog."""
    MOVIE_DAY = "movie_day"   # /trending/movie/day
    TV_WEEK = "tv_week"       # /trending/tv/week
    CHARTS = [(MOVIE_DAY, "Movies today"), (TV_WEEK, "Shows this week")]

    chart = models.CharField(max_length=16, choices=CHARTS)
    position = models.PositiveSmallIntegerField()   # 1 = first on TMDB's list (gaps: titles we lack)
    title = models.ForeignKey(Title, on_delete=models.CASCADE, related_name="+")
    synced_at = models.DateTimeField()

    class Meta:
        ordering = ["chart", "position"]
        constraints = [
            models.UniqueConstraint(fields=["chart", "position"], name="uniq_chart_position"),
        ]

    def __str__(self):
        return f"{self.chart} #{self.position}: {self.title_id}"


class Provider(models.Model):
    """
    A streaming provider. Links are built on the fly as domain + path template, so
    changing a domain or adding a provider never touches Title/Episode rows.
    Path placeholders: {tmdb_id} {imdb_id} {season} {episode}
    """
    UP, DOWN, UNKNOWN = "up", "down", "unknown"
    STATUSES = [(UP, "Up"), (DOWN, "Down"), (UNKNOWN, "Unknown")]

    key = models.SlugField(max_length=40, unique=True)
    label = models.CharField(max_length=80)
    domain = models.CharField(max_length=200, help_text="e.g. https://vidfast.pro")
    backup_domains = models.TextField(
        blank=True, default="",
        help_text="One per line. Tried in order by the health check when the main domain is down.",
    )
    movie_path = models.CharField(max_length=500, blank=True, default="", help_text="e.g. /movie/{tmdb_id}")
    episode_path = models.CharField(
        max_length=500, blank=True, default="", help_text="e.g. /tv/{tmdb_id}/{season}/{episode}"
    )
    start_param = models.CharField(
        max_length=20, blank=True, default="",
        help_text="Query parameter to start at a time in seconds (resume), e.g. startAt or t. Empty: not supported.",
    )
    sends_events = models.BooleanField(
        default=False,
        help_text="The player reports playback to the page (postMessage). Lets the site tell a source "
                  "that plays from one that doesn't, and offer the next source when it stays silent.",
    )
    enabled = models.BooleanField(default=True)
    priority = models.PositiveSmallIntegerField(default=100, help_text="Lower shows first.")
    auto_switch = models.BooleanField(
        default=True,
        help_text="Let the health check move to a backup domain, or follow a redirect to a new domain.",
    )

    # provider scout (provider_scraper/ on the mini PC, manage.py import_providers): its nightly
    # check plays the test titles on every provider; shown in the admin
    scout_check = models.CharField(max_length=300, blank=True, default="",
                                   help_text="The scout's last nightly playback check.")
    scout_score = models.FloatField(
        null=True, blank=True,
        help_text="Share of the test titles the scout's last nightly check played (0-1). Ranks sources "
                  "that have no success rate yet, and the automatic switch tries the best ones first.",
    )
    scout_anime = models.FloatField(
        null=True, blank=True,
        help_text="Share of the anime test episodes (One Piece, late seasons too) the scout's last nightly "
                  "check played (0-1, empty: not tested). For anime, the sources that missed them are tried last.",
    )

    # filled by the health check (check_providers)
    status = models.CharField(max_length=10, choices=STATUSES, default=UNKNOWN)
    status_detail = models.CharField(max_length=300, blank=True, default="")
    checked_at = models.DateTimeField(null=True, blank=True)
    suggested_domain = models.CharField(max_length=200, blank=True, default="")
    domain_changed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["priority", "id"]

    def __str__(self):
        return f"{self.label} ({self.domain})"

    def backups(self):
        return [d.strip().rstrip("/") for d in self.backup_domains.splitlines() if d.strip()]


class ProviderCheck(models.Model):
    """One health check of a provider (check_providers): uptime history for the admin dashboard."""
    provider_key = models.CharField(max_length=40, db_index=True)
    checked_at = models.DateTimeField(auto_now_add=True, db_index=True)
    status = models.CharField(max_length=10)
    detail = models.CharField(max_length=300, blank=True, default="")


class JobRun(models.Model):
    """One run of a scheduled command (syncs, home builds, alerts...): shown on the admin dashboard."""
    name = models.CharField(max_length=60, db_index=True)
    started_at = models.DateTimeField(auto_now_add=True, db_index=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    ok = models.BooleanField(null=True)  # None = still running (or killed)
    summary = models.TextField(blank=True, default="")  # last lines it printed
    error = models.TextField(blank=True, default="")

    class Meta:
        indexes = [models.Index(fields=["name", "-started_at"])]

    @property
    def duration(self):
        return (self.finished_at - self.started_at) if self.finished_at else None


# ============ Catalog translations (users/localize.py, sync_tmdb_translations) ============
# The Title / Episode rows hold the English texts (TMDB en-US). Other languages live here, one
# row per (item, language), filled from TMDB's translations; the API swaps them in for the
# language of the request. A missing row (or an empty field) falls back to English.

class TitleTranslation(models.Model):
    title = models.ForeignKey(Title, on_delete=models.CASCADE, related_name="translations")
    language = models.CharField(max_length=8)  # app code: fr, es, de, it, ja, zh
    name = models.CharField(max_length=255, blank=True, default="")  # movie title / show name
    overview = models.TextField(blank=True, default="")
    tagline = models.CharField(max_length=255, blank=True, default="")
    # overview translated by Claude from the English one (manage.py translate_titles): only where TMDB
    # has none; sync_tmdb_translations replaces it as soon as TMDB has a real one
    machine_translated = models.BooleanField(default=False)
    synced_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["title", "language"], name="uniq_title_translation")]
        indexes = [models.Index(fields=["language", "name"])]  # search by translated name

    def __str__(self):
        return f"{self.title_id} [{self.language}] {self.name}"


class EpisodeTranslation(models.Model):
    episode = models.ForeignKey(Episode, on_delete=models.CASCADE, related_name="translations")
    language = models.CharField(max_length=8)
    name = models.CharField(max_length=300, blank=True, default="")
    overview = models.TextField(blank=True, default="")
    synced_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["episode", "language"], name="uniq_episode_translation")]

    def __str__(self):
        return f"{self.episode_id} [{self.language}] {self.name}"
