# reco/trial.py
"""
"Try without an account" (ROADMAP 9.13): a signed-out visitor says what they like and gets a home
page built from it. Playing needs an account.

  GET /api/trial/                      -> {"min_picks": 3, "titles": [...], "presets": [{"key", "image"}]}
  GET /api/trial/home/?titles=1,2,3    -> {"rows": [...], "picks": [ids]}
  GET /api/trial/home/?preset=anime    -> the same, from the preset's best-known titles

Nothing is saved: no account, no profile, no row in the database. The picks stay in the browser,
which sends them to /api/taste/ once the visitor has a profile (frontend utils/trial.js). No AI
call. Answers are cached, requests limited per IP (throttle "trial").

Not the real home page's ranking: on the full catalog it put titles nobody knows first (Interstellar
+ Inception + The Matrix gave "Bikini Hackers"), and a visitor judges the site on this one page.
Here: only titles with enough votes, by how close they are to the picks (the same embeddings), the
genres they share, then rating and votes.

We don't know the visitor's age: nothing above R, and unrated titles only when they're for families.
"""
import math
from collections import Counter

import numpy as np
from django.core.cache import cache
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from users.i18n import current_language
from users.maturity import allowed_titles_q
from users.models import Profile, Title
from users.sections import ANIME, KDRAMA
from users.throttles import _IPRateThrottle

from .taste import MIN_PICKS, MIN_VOTES, taste_choices

MAX_PICKS = 20
PRESET_SEEDS = 5           # titles a preset stands for (they become the new profile's likes)
ROW_SIZE = 18
MIN_ROW = 4                # a shorter row isn't worth its line
BECAUSE_ROWS = 2
KNOWN_MAX = 6000           # the most voted titles are the candidates
SECTION_MIN_VOTES = 20     # anime / K-dramas get fewer votes on TMDB
SEED_MIN_VOTES = 2000      # a preset's titles: known by everyone (fewer votes only if it can't be filled)
GEM_MAX_VOTES = 3000       # "Hidden gems": well rated, not seen by everybody
CACHE_TTL = 1800

# key -> genres (any of them), or a section (users/sections.py). The app words the names.
PRESETS = {
    "thrills": {"genres": {"thriller", "horror"}},
    "anime": {"section": ANIME},
    "kdrama": {"section": KDRAMA},
    "scifi": {"genres": {"science fiction"}},  # not TMDB's "Sci-Fi & Fantasy" for shows: Game of Thrones
    "comedy": {"genres": {"comedy"}},
    "action": {"genres": {"action", "action & adventure"}},
    "romance": {"genres": {"romance"}},
    "family": {"genres": {"family", "kids"}, "age": "PG"},
}


class TrialRateThrottle(_IPRateThrottle):
    scope = "trial"


def _visitor(age="R"):
    """A profile that is never saved: what the recommendation code reads (language, age limit)."""
    return Profile(name="", age_restriction=age, language_preference=current_language())


def _genres(title):
    return [g.strip().lower() for g in (title.genre or "").split(",") if g.strip()]


def preset_seeds(key, k=PRESET_SEEDS):
    """The preset's best-known titles, the ones where it's the main genre first."""
    from .views import _cached_ids, _released_titles

    preset = PRESETS[key]
    ck = f"reco:trial:seeds:v2:{key}"
    ids = cache.get(ck)
    if ids is None:
        base = (
            Title.objects.filter(vote_count__gte=MIN_VOTES).exclude(poster="")
            .filter(allowed_titles_q(_visitor(preset.get("age", "R"))))
        )
        if preset.get("section"):
            ids = list(base.filter(section=preset["section"]).order_by("-popularity", "id").values_list("id", flat=True)[:k])
        else:
            popular = _cached_ids(
                "popular_seed",
                lambda: _released_titles().order_by("-popularity", "-vote_average").values_list("id", flat=True)[:1200],
            )
            order = {tid: i for i, tid in enumerate(popular)}
            found = [
                t for t in base.filter(id__in=popular).exclude(section=ANIME).only("id", "genre", "vote_count")
                if preset["genres"] & set(_genres(t))
            ]
            found.sort(key=lambda t: (t.vote_count < SEED_MIN_VOTES, _genres(t)[0] not in preset["genres"], order[t.id]))
            ids = [t.id for t in found[:k]]
        cache.set(ck, ids, CACHE_TTL)
    return ids


def _candidates(age):
    """[(id, genres, section, rating, votes, popularity)]: the titles a trial page is made of."""
    from .views import _released_titles

    ck = f"reco:trial:known:v1:{age}"
    rows = cache.get(ck)
    if rows is None:
        base = _released_titles().exclude(poster="", landscape_image="").filter(allowed_titles_q(_visitor(age)))
        fields = ("id", "genre", "section", "vote_average", "vote_count", "popularity")
        found = {r[0]: r for r in base.filter(vote_count__gte=MIN_VOTES).order_by("-vote_count")
                 .values_list(*fields)[:KNOWN_MAX]}
        for r in (base.filter(section__in=[ANIME, KDRAMA], vote_count__gte=SECTION_MIN_VOTES)
                  .order_by("-vote_count").values_list(*fields)[:KNOWN_MAX]):
            found.setdefault(r[0], r)
        rows = [
            (tid, [g.strip().lower() for g in (genre or "").split(",") if g.strip()], section,
             float(rating or 0), int(votes or 0), float(pop or 0))
            for tid, genre, section, rating, votes, pop in found.values()
        ]
        cache.set(ck, rows, CACHE_TTL)
    return rows


def _closeness(ids, seed_ids):
    """Cosine similarity, ids x seeds (0 without an embedding)."""
    from .views import _embeddings

    embs = _embeddings(list(dict.fromkeys([*ids, *seed_ids])))
    dim = next((len(embs[i]) for i in seed_ids if embs.get(i) is not None), 0)
    if not dim:
        return np.zeros((len(ids), len(seed_ids)), dtype=np.float32)

    def unit(tids):
        m = np.zeros((len(tids), dim), dtype=np.float32)
        for k, tid in enumerate(tids):
            v = embs.get(tid)
            if v is not None and len(v) == dim:
                m[k] = v / (float(np.linalg.norm(v)) or 1.0)
        return m

    return unit(ids) @ unit(seed_ids).T


def build_trial_home(seed_ids, preset=None):
    """{"rows": [...]} for these titles (shape: reco.views.build_home_payload_exact)."""
    from .views import DISPLAY_ONLY_FIELDS, WHY_FIELDS, _row_items

    age = PRESETS[preset].get("age", "R") if preset else "R"
    section = PRESETS[preset].get("section") if preset else None
    by_id = {t.id: t for t in Title.objects.filter(id__in=seed_ids).only("id", "title", "genre")}
    seeds = [by_id[i] for i in seed_ids if i in by_id]
    seed_ids = [t.id for t in seeds]
    seed_genres = [set(_genres(t)) for t in seeds]

    titles = [c for c in _candidates(age) if c[0] not in by_id]
    if not titles:
        return {"rows": []}
    close = _closeness([c[0] for c in titles], seed_ids)
    # genres shared with each pick (Jaccard), and how good / known the title is, both 0 to 1
    shared = np.array([[len(g & set(c[1])) / (len(g | set(c[1])) or 1) for g in seed_genres] for c in titles])
    quality = np.array([
        0.6 * min(max((rating - 6) / 2.5, 0), 1) + 0.4 * min(math.log1p(votes) / math.log1p(20000), 1)
        for _, _, _, rating, votes, _ in titles
    ])
    per_seed = close + 0.35 * shared + 0.25 * quality[:, None]
    overall = 0.6 * per_seed.max(axis=1) + 0.4 * per_seed.mean(axis=1)
    closest = per_seed.argmax(axis=1)
    everything = range(len(titles))
    related = [k for k in everything if titles[k][2] == section] if section else [
        k for k in everything if shared[k].max() > 0]

    def best(keys, score):
        return sorted(keys, key=lambda k: -score[k])

    planned = [("for_you", "For you", best(related, overall))]
    if section:
        planned.append((section, "Popular anime" if section == ANIME else "Popular K-dramas",
                        best(related, [c[5] for c in titles])))
    else:
        if not preset:  # a preset's titles were not picked one by one: no "because you liked"
            for n, seed in enumerate(seeds[:BECAUSE_ROWS]):
                planned.append((f"because_liked:{seed.id}", f"Because you liked {seed.title}",
                                best([k for k in everything if shared[k][n] > 0], per_seed[:, n])))
        top = Counter(_genres(t)[0] for t in seeds if _genres(t)).most_common(2)
        for g, _ in top:
            planned.append((f"genre:{g}", f"More {g.title()}", best([k for k in everything if g in titles[k][1]], overall)))
    planned.append(("hidden_gems", "Hidden gems", best(
        [k for k in everything if titles[k][3] >= 7.4 and titles[k][4] < GEM_MAX_VOTES], overall)))
    planned.append(("popular", "Popular right now", best(
        [k for k in everything if titles[k][4] >= MIN_VOTES], [c[5] for c in titles])))

    used, plan = set(), []
    for row_type, name, keys in planned:
        picked = [k for k in keys if k not in used][:ROW_SIZE]
        if len(picked) >= MIN_ROW:
            plan.append((row_type, name, picked))
            used.update(picked)

    shown = [titles[k][0] for k in used]
    display = {t.id: t for t in Title.objects.filter(id__in=shown).only(*DISPLAY_ONLY_FIELDS, *WHY_FIELDS)}
    rows = []
    for row_type, name, keys in plan:
        reasons = None
        if row_type == "for_you":  # "Similar to Heat, which you liked" (a preset: not "liked")
            reasons = {titles[k][0]: (seeds[closest[k]].title, not preset, seeds[closest[k]].id) for k in keys}
        objs = [display[titles[k][0]] for k in keys if titles[k][0] in display]
        rows.append({"row_type": row_type, "title": name, "items": _row_items(row_type, objs, reasons)})
    return {"rows": rows}


class TrialView(APIView):
    """What a visitor can pick from."""
    authentication_classes = []  # an expired token left in the browser must not be refused
    permission_classes = [AllowAny]
    throttle_classes = [TrialRateThrottle]

    def get(self, request):
        ck = f"reco:trial:choices:v1:{current_language()}"
        data = cache.get(ck)
        if data is None:
            seeds = {key: preset_seeds(key) for key in PRESETS}
            art = dict(
                Title.objects.filter(id__in={i for ids in seeds.values() for i in ids})
                .exclude(landscape_image="").values_list("id", "landscape_image")
            )
            presets, used = [], set()
            for key, ids in seeds.items():
                if not ids:
                    continue  # nothing of that kind in the catalog
                # each tile its own picture: a title is often in two presets
                pick = next((i for i in ids if art.get(i) and i not in used), None)
                used.add(pick)
                presets.append({"key": key, "image": art.get(pick) or ""})
            data = {
                "min_picks": MIN_PICKS,
                "presets": presets,
                "titles": [
                    {"id": t.id, "type": t.type, "title": t.title, "poster": t.poster, "release_year": t.release_year}
                    for t in taste_choices(_visitor())
                ],
            }
            cache.set(ck, data, CACHE_TTL)
        return Response(data)


class TrialHomeView(APIView):
    """The home page of a visitor's picks."""
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [TrialRateThrottle]

    def get(self, request):
        from .views import _describe_rows

        preset = request.query_params.get("preset") or None
        if preset:
            if preset not in PRESETS:
                return Response({"detail": "unknown preset"}, status=400)
            seed_ids = preset_seeds(preset)
        else:
            raw = (request.query_params.get("titles") or "").split(",")
            if len(raw) > MAX_PICKS or not all(r.isascii() and r.isdigit() and len(r) < 10 for r in raw):
                return Response({"detail": f"titles must be 1 to {MAX_PICKS} ids"}, status=400)
            wanted = list(dict.fromkeys(int(r) for r in raw))
            known = set(Title.objects.filter(id__in=wanted).filter(allowed_titles_q(_visitor()))
                        .values_list("id", flat=True))
            seed_ids = [i for i in wanted if i in known]
        if not seed_ids:
            return Response({"detail": "no such titles"}, status=404)

        which = preset or ",".join(map(str, sorted(seed_ids)))
        ck = f"reco:trial:home:v2:{current_language()}:{which}"
        payload = cache.get(ck)
        if payload is None:
            payload = build_trial_home(seed_ids, preset)
            cache.set(ck, payload, CACHE_TTL)
        return Response({**_describe_rows(payload, _visitor()), "picks": seed_ids})
