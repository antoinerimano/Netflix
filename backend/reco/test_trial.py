"""ROADMAP 9.13 "Try without an account": a personal home page for a visitor, nothing saved."""
import numpy as np
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from users.models import Profile, Title, TitleTranslation, User
from . import views
from .models import RecoHomeSnapshot, TitleAction, TitleEmbedding, TitleRating
from .trial import PRESET_SEEDS
from .views import MODEL_NAME


class TrialTests(TestCase):
    def setUp(self):
        cache.clear()
        views._emb_cache.clear()  # kept per process: ids come back from one test to the next
        self.client = APIClient()
        self.pop = 1000

    def make(self, name, genre="Action", maturity=2, kind="movie", lang="en", **kw):
        self.pop -= 1
        return Title.objects.create(
            type=kind, title=name, genre=genre, primary_genre_norm=genre.split(",")[0].lower(),
            original_language=lang, vote_count=kw.pop("vote_count", 5000), poster="https://image.tmdb.org/t/p/original/x.jpg",
            landscape_image=f"https://image.tmdb.org/t/p/original/{self.pop}.jpg",
            vote_average=7.5, popularity=self.pop, maturity=maturity,
            release_date="2000-01-01" if kind == "movie" else "",
            first_air_date="2000-01-01" if kind == "tv" else "", **kw)

    def embed(self, title, *vector):
        TitleEmbedding.objects.create(title=title, model_name=MODEL_NAME, dim=len(vector),
                                      vector_blob=np.array(vector, dtype=np.float32).tobytes())

    def home(self, query, **headers):
        return self.client.get(f"/api/trial/home/?{query}", **headers)

    def shown(self, res):
        return {i["title"] for row in res.data["rows"] for i in row["items"]}

    def test_choices_and_presets(self):
        for i in range(4):
            self.make(f"Action {i}")
        self.make("Scary", "Horror, Thriller")
        self.make("Anime", "Animation", kind="tv", lang="ja")
        self.make("Adults only", "Action", maturity=4)
        self.make("Unrated", "Action", maturity=None)
        self.make("Unrated family", "Family", maturity=None)
        res = self.client.get("/api/trial/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["min_picks"], 3)
        names = {t["title"] for t in res.data["titles"]}
        self.assertIn("Action 0", names)
        self.assertIn("Unrated family", names)
        self.assertFalse(names & {"Adults only", "Unrated"})
        # only the presets the catalog can fill
        self.assertEqual([p["key"] for p in res.data["presets"]], ["thrills", "anime", "action", "family"])
        self.assertTrue(all(p["image"] for p in res.data["presets"]))

    def test_home_from_picks(self):
        liked = self.make("Liked", "Action, Drama")
        self.embed(liked, 1, 0)
        for i in range(20):
            self.embed(self.make(f"Far {i}", "Action, Drama"), 0, 1)
        for i in range(18):
            self.embed(self.make(f"Close {i}", "Action, Drama"), 1, 0.1)
        self.embed(self.make("Nobody knows it", "Action, Drama", vote_count=12), 1, 0)
        self.embed(self.make("Adults only", "Action, Drama", maturity=4), 1, 0)

        res = self.home(f"titles={liked.id},999999")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["picks"], [liked.id])  # unknown id ignored
        first = res.data["rows"][0]
        self.assertEqual(first["row_type"], "for_you")
        # the closest ones, though the others are as good and more popular
        self.assertEqual({i["title"] for i in first["items"]}, {f"Close {i}" for i in range(18)})
        self.assertEqual(first["items"][0]["why_key"]["title"], "Liked")
        self.assertTrue(first["items"][0]["why_key"]["liked"])
        self.assertFalse(self.shown(res) & {"Liked", "Adults only", "Nobody knows it"})
        # a title shows once on the page
        ids = [i["id"] for r in res.data["rows"] for i in r["items"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_without_embeddings_the_genres_decide(self):
        liked = self.make("Liked", "Comedy, Romance")
        for i in range(20):
            self.make(f"Action {i}", "Action")
        for i in range(6):
            self.make(f"Romcom {i}", "Comedy, Romance")
        first = self.home(f"titles={liked.id}").data["rows"][0]
        self.assertEqual({i["title"] for i in first["items"]}, {f"Romcom {i}" for i in range(6)})

    def test_because_row_names_the_pick_in_the_visitors_language(self):
        liked = self.make("The Pick")
        TitleTranslation.objects.create(title=liked, language="fr", name="Le Choix", overview="")
        for i in range(30):  # more than "For you" takes
            self.make(f"Close {i}")
        res = self.home(f"titles={liked.id}", HTTP_ACCEPT_LANGUAGE="fr")
        row = next(r for r in res.data["rows"] if r["row_type"] == f"because_liked:{liked.id}")
        self.assertEqual(row["params"]["title"], "Le Choix")

    def test_home_from_a_preset(self):
        for i in range(12):
            self.make(f"Anime {i}", "Animation", kind="tv", lang="ja")
        res = self.home("preset=anime")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data["picks"]), PRESET_SEEDS)
        self.assertFalse([r for r in res.data["rows"] if r["row_type"].startswith("because_liked")])
        self.assertTrue(self.shown(res))

    def test_the_family_preset_stays_at_pg(self):
        for i in range(12):
            self.make(f"Family {i}", "Family", maturity=1)
            self.make(f"Teen {i}", "Family", maturity=2)
        self.assertTrue(all(n.startswith("Family") for n in self.shown(self.home("preset=family"))))

    def test_bad_requests(self):
        adult = self.make("Adults only", maturity=4)
        for q in ("", "titles=", "titles=a,b", "titles=1;2", "preset=nope", "titles=" + ",".join("1" * 1 for _ in range(21))):
            self.assertEqual(self.home(q).status_code, 400, q)
        self.assertEqual(self.home("titles=999999").status_code, 404)
        self.assertEqual(self.home(f"titles={adult.id}").status_code, 404)

    def test_an_expired_token_is_ignored_and_nothing_is_saved(self):
        ids = [self.make(f"Action {i}").id for i in range(8)]
        self.client.credentials(HTTP_AUTHORIZATION="Bearer not-a-token")
        self.assertEqual(self.client.get("/api/trial/").status_code, 200)
        self.assertEqual(self.home(f"titles={ids[0]}").status_code, 200)
        for model in (User, Profile, TitleRating, TitleAction, RecoHomeSnapshot):
            self.assertEqual(model.objects.count(), 0, model)
