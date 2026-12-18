from rest_framework import serializers
from django.db import models
from django.db.models import Count
from django.utils import timezone
from .models import User, Subscription, Profile, PaymentHistory, Title, TVShowExtras, Season, Episode, Actor
import re
import time

from .i18n import DEFAULT_LANGUAGE, to_app_language

class UserSerializer(serializers.ModelSerializer):
    subscription = serializers.SerializerMethodField()

    def get_subscription(self, obj):
        qs = (Subscription.objects
            .filter(user=obj)
            .order_by(
                models.Case(
                    models.When(status='Active', then=0),
                    default=1,
                    output_field=models.IntegerField()
                ),
                '-start_date',
                '-id',
            ))
        sub = qs.first()
        return SubscriptionSerializer(sub).data if sub else None

    class Meta:
        model = User
        # never expose the password hash or let clients grant themselves privileges
        exclude = ['password', 'groups', 'user_permissions']
        read_only_fields = [
            'is_staff', 'is_superuser', 'is_active', 'last_login',
            'stripe_customer_id', 'created_at', 'updated_at', 'monthly_email_changed_at',
        ]

    # the date of each yes / no to the monthly email is kept: proof of consent
    def create(self, validated_data):
        if validated_data.get('monthly_email'):
            validated_data['monthly_email_changed_at'] = timezone.now()
        return super().create(validated_data)

    def update(self, instance, validated_data):
        if validated_data.get('monthly_email', instance.monthly_email) != instance.monthly_email:
            validated_data['monthly_email_changed_at'] = timezone.now()
        return super().update(instance, validated_data)

class SubscriptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subscription
        fields = '__all__'
        read_only_fields = ['user']

APPEARANCE_KEYS = ("font", "accent", "background")
APPEARANCE_VALUE = re.compile(r"^[a-z0-9-]{1,24}$")


class ProfileSerializer(serializers.ModelSerializer):
    def validate_appearance(self, value):
        # ids only (the frontend knows what they mean): no free CSS can be stored or sent back
        if value in (None, ""):
            return {}
        if not isinstance(value, dict):
            raise serializers.ValidationError("Expected an object.")
        clean = {}
        for key, val in value.items():
            if key not in APPEARANCE_KEYS or not isinstance(val, str) or not APPEARANCE_VALUE.match(val):
                raise serializers.ValidationError(f"Invalid appearance value: {key}.")
            clean[key] = val
        return clean

    def validate_language_preference(self, value):
        # one code per language, the app's (users/i18n.py): "fr-FR" -> "fr", "jp" -> "ja"
        return to_app_language(value, DEFAULT_LANGUAGE)

    class Meta:
        model = Profile
        fields = '__all__'
        read_only_fields = ['user']

class PaymentHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentHistory
        fields = '__all__'
        read_only_fields = ['user']

class EpisodeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Episode
        fields = (
            "id", "tmdb_id", "episode_number", "name", "overview",
            "air_date", "still_path", "vote_average", "vote_count", "runtime",
            "imdb_code",
        )


class SeasonSerializer(serializers.ModelSerializer):
    episodes = EpisodeSerializer(many=True, read_only=True)
    class Meta:
        model = Season
        fields = ("season_number", "name", "overview", "air_date", "poster", "episodes")

class TVExtrasSerializer(serializers.ModelSerializer):
    class Meta:
        model = TVShowExtras
        fields = ("number_of_seasons", "number_of_episodes", "in_production", "episode_run_time", "network_names")


class ActorSerializer(serializers.ModelSerializer):
    photo = serializers.SerializerMethodField()
    appearances = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Actor
        fields = ["id", "name", "tmdb_id", "profile_path", "photo", "character", "appearances"]

    def get_photo(self, obj):
        if not obj.profile_path:
            return None
        return f"https://image.tmdb.org/t/p/w185{obj.profile_path}"


# In-process cache: rebuild at most once every 5 minutes
_appearance_cache = {"data": {}, "ts": 0.0}
_CACHE_TTL = 300

def _get_actor_appearance_counts():
    """
    Returns {tmdb_id: count} showing how many titles each actor appears in globally.
    Cached for 5 min — one simple COUNT query, no subqueries.
    """
    now = time.time()
    if now - _appearance_cache["ts"] < _CACHE_TTL and _appearance_cache["data"]:
        return _appearance_cache["data"]
    rows = (
        Actor.objects
        .exclude(tmdb_id__isnull=True)
        .values('tmdb_id')
        .annotate(n=Count('id'))
    )
    result = {row['tmdb_id']: row['n'] for row in rows}
    _appearance_cache["data"] = result
    _appearance_cache["ts"] = now
    return result


class TitleSerializer(serializers.ModelSerializer):
    tv_extras = TVExtrasSerializer(read_only=True)
    seasons = SeasonSerializer(many=True, read_only=True)
    actors = serializers.SerializerMethodField()
    # "Contains: Violence · Strong language" on the title page (roadmap 8.4): the AI tags already
    # saved by manage.py tag_titles (reco/tags.py CONTENT_NOTES), [] when untagged. No AI call here.
    content_notes = serializers.SerializerMethodField()

    def get_content_notes(self, obj):
        from reco.models import TitleTags
        from reco.tags import CONTENT_NOTES

        try:
            notes = obj.tags.note_list()
        except TitleTags.DoesNotExist:
            return []
        # always in the same order on every page (the vocabulary's), only known values
        return [n for n in CONTENT_NOTES if n in notes]

    def get_actors(self, obj):
        counts = _get_actor_appearance_counts()
        actors_sorted = sorted(
            obj.actors.all(),
            key=lambda a: counts.get(a.tmdb_id, 0),
            reverse=True
        )
        for a in actors_sorted:
            a.appearances = counts.get(a.tmdb_id, 0)
        return ActorSerializer(actors_sorted, many=True).data

    def to_representation(self, obj):
        data = super().to_representation(obj)
        # the trailer the title page plays: TMDB's, or the video the trailer worker used instead
        # when TMDB's is gone / blocked / not the title's (users/trailers.py shown_trailer_url)
        if "trailer_url" in data:
            from .trailers import shown_trailer_url

            data["trailer_url"] = shown_trailer_url(obj.trailer_url, obj.trailer_clip_url, obj.trailer_clip_for)
        data.pop("trailer_clip_for", None)
        return data

    class Meta:
        model = Title
        fields = "__all__"

class TitleListSerializer(serializers.ModelSerializer):
    class Meta:
        model = Title
        fields = (
            "id", "type",
            "title",
            "poster", "landscape_image",
            "release_date", "first_air_date",  # shows: the year on grid cards
            "genre", "rating",
            "director", "cast", "trailer_clip_url", "description"
        )

class TitleHomeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Title
        fields = (
            "id", "type",
            "title",
            "landscape_image",
            "poster",  # card image when there is no landscape image (~10% of titles)
            "release_year",
            "rating",
            "description",
            "trailer_clip_url"
        )