# reco/campaigns.py
"""
The monthly email (ROADMAP 9.14): titles picked for each account, once a month, to the accounts
that said yes (User.monthly_email). `manage.py monthly_email` runs every day and does what's due:

  1. from the 2nd: creates the month's campaign and emails staff a test of each version;
  2. nothing leaves before someone approves it in the admin (Mail campaigns > Approve);
  3. approved: CAMPAIGN_DAILY_LIMIT emails a day (Brevo's free plan allows 300), people active
     lately first. The list is read from the database every day: new accounts in, unsubscribed out;
  4. too many refusals, unsubscribes, bounces or spam complaints: paused, staff told;
  5. a week after the last email: the results, to staff.

Sent through Brevo's own SMTP settings (BREVO_SMTP_*), never through the account that sends the
password resets: a spam complaint here must not stop those. No AI: the titles come from the same
embeddings as the recommendations (reco/trial.py).

Links go through /api/mail/go/<token>/<n>/ to count clicks (opens aren't tracked: mail apps load
the images by themselves). The token is random, only good for that and for unsubscribing.
"""
import logging
import math
import re
import smtplib
from collections import Counter
from datetime import timedelta

import numpy as np
import requests
from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.db.models import Count, Max, Q
from django.template.loader import render_to_string
from django.utils import formats, timezone
from django.utils.translation import gettext

from users.emails import COMPANY_NAME, RTL_LANGUAGES
from users.i18n import language_of, to_app_language
from users.localize import title_names
from users.maturity import R, profile_max_level
from users.models import Profile, Title, User

from .models import MailSend, MyListItem, TitleAction, TitleRating, WatchEvent, WatchProgress

log = logging.getLogger(__name__)

DRAFT_DAY = 2
TITLES = 5
SEEDS = 12                             # the likes / titles watched last that the picks start from
ACTIVE_DAYS = 30
RECENT_DAYS = 120                      # "just out", for the people who haven't come for a while
NO_CLICK_LIMIT = 3                     # this many emails in a row without a click or a visit...
SLOW_DAYS = 80                         # ...then one every three months
MAX_ERRORS_IN_A_ROW = 5
REPORT_AFTER = timedelta(days=7)
# the safety stop, once enough emails left to judge
MIN_TO_JUDGE = 100
MAX_REFUSED, MAX_UNSUBSCRIBED, MAX_BOUNCED, MAX_SPAM = 0.05, 0.05, 0.05, 0.003
BREVO_REPORT_URL = "https://api.brevo.com/v3/smtp/statistics/aggregatedReport"

ACTIVE, QUIET, NEW = MailSend.ACTIVE, MailSend.QUIET, MailSend.NEW
AGES = {0: "G", 1: "PG", 2: "PG-13", 3: "R"}


class NotConfigured(Exception):
    """No Brevo SMTP settings: nothing may be sent (never through the password-reset account)."""


# ---------- who ----------

def last_activity():
    """{user id: when one of its profiles last did something}"""
    return dict(TitleAction.objects.order_by().values_list("profile__user_id").annotate(last=Max("created_at")))


def segment_of(last, now):
    if last is None:
        return NEW
    return ACTIVE if last >= now - timedelta(days=ACTIVE_DAYS) else QUIET


def tired_ids(activity, now):
    """Accounts whose last NO_CLICK_LIMIT emails got no click and no visit: one every SLOW_DAYS."""
    history = {}
    for user_id, sent_at, clicked_at in (
        MailSend.objects.filter(status=MailSend.SENT).order_by("-sent_at").values_list("user_id", "sent_at", "clicked_at")
    ):
        history.setdefault(user_id, []).append((sent_at, clicked_at))
    tired = set()
    for user_id, sends in history.items():
        recent = sends[:NO_CLICK_LIMIT]
        if len(recent) < NO_CLICK_LIMIT or any(clicked for _, clicked in recent):
            continue
        last = activity.get(user_id)
        if last and last > recent[-1][0]:
            continue
        if recent[0][0] > now - timedelta(days=SLOW_DAYS):
            tired.add(user_id)
    return tired


def recipients(campaign=None, now=None):
    """[(user, segment)] still to email: active lately first, then new accounts, then the others."""
    now = now or timezone.now()
    activity = last_activity()
    skip = tired_ids(activity, now)
    if campaign is not None and campaign.pk:
        skip |= set(campaign.sends.values_list("user_id", flat=True))
    people = [
        (u, segment_of(activity.get(u.id), now))
        for u in User.objects.filter(is_active=True, monthly_email=True).exclude(email="")
        if u.id not in skip
    ]
    order = {ACTIVE: 0, NEW: 1, QUIET: 2}

    def key(item):
        user, segment = item
        when = activity.get(user.id) or user.created_at
        return order[segment], -when.timestamp()

    return sorted(people, key=key)


def profile_for(user):
    """The profile the email is about: the one used last, a Kids one only if there's no other."""
    profiles = list(Profile.objects.filter(user=user).annotate(last=Max("titleaction__created_at")))
    if not profiles:
        return None
    return max(profiles, key=lambda p: (not p.is_kids, p.last.timestamp() if p.last else 0, -p.id))


# ---------- which titles ----------

def _seeds(profile):
    """(titles the profile liked then watched, the latest first; which ones it liked)"""
    if profile is None:
        return [], set()
    liked = list(TitleRating.objects.filter(profile=profile, value=TitleRating.LIKE)
                 .order_by("-updated_at").values_list("title_id", flat=True)[:SEEDS])
    watched = list(WatchEvent.objects.filter(profile=profile).order_by("-watched_at")
                   .values_list("title_id", flat=True)[:SEEDS * 4])
    disliked = set(TitleRating.objects.filter(profile=profile, value=TitleRating.DISLIKE).values_list("title_id", flat=True))
    return [i for i in dict.fromkeys([*liked, *watched]) if i not in disliked][:SEEDS], set(liked)


def _known_to(user, profile):
    """Titles not worth an email: seen, rated, refused, in the list, or in an earlier email."""
    ids = set()
    if user.created_at:  # not the made-up user of a test
        ids = {i for titles in MailSend.objects.filter(user=user).values_list("titles", flat=True) for i in titles}
    if profile is not None:
        for model in (TitleRating, WatchEvent, WatchProgress, MyListItem):
            ids |= set(model.objects.filter(profile=profile).values_list("title_id", flat=True))
        ids |= set(
            TitleAction.objects.filter(profile=profile, action__in=["watched", "not_interested", "dislike", "outbound"])
            .values_list("title_id", flat=True)
        )
    return ids


def recent_ids(now):
    """Titles that came out in the last RECENT_DAYS."""
    today = timezone.localdate(now)
    since, until = (today - timedelta(days=RECENT_DAYS)).isoformat(), today.isoformat()
    return set(
        Title.objects.filter(
            Q(type=Title.MOVIE, release_date__gte=since, release_date__lte=until)
            | Q(type=Title.TV, first_air_date__gte=since, first_air_date__lte=until)
        ).values_list("id", flat=True)
    )


def pick_titles(user, profile, segment, recent=frozenset(), k=TITLES):
    """[{"title": Title, "because": Title | None}], best first."""
    from .trial import _candidates, _closeness, _genres

    level = profile_max_level(profile)
    age = AGES[R if level is None else min(level, R)]  # an email opens anywhere: nothing above R
    seed_ids, liked = _seeds(profile)
    skip = _known_to(user, profile) | set(seed_ids)
    titles = [c for c in _candidates(age) if c[0] not in skip]
    if not titles:
        return []
    by_id = {t.id: t for t in Title.objects.filter(id__in=seed_ids).only("id", "title", "genre")}
    seeds = [by_id[i] for i in seed_ids if i in by_id]

    quality = np.array([
        0.6 * min(max((rating - 6) / 2.5, 0), 1) + 0.4 * min(math.log1p(votes) / math.log1p(20000), 1)
        for _, _, _, rating, votes, _ in titles
    ])
    closest = None
    if seeds:
        genres = [set(_genres(t)) for t in seeds]
        shared = np.array([[len(g & set(c[1])) / (len(g | set(c[1])) or 1) for g in genres] for c in titles])
        per_seed = _closeness([c[0] for c in titles], [t.id for t in seeds]) + 0.35 * shared
        closest = per_seed.argmax(axis=1)
        score = 0.6 * per_seed.max(axis=1) + 0.4 * per_seed.mean(axis=1) + 0.25 * quality
    else:  # nothing known about them: what everybody is watching
        popularity = np.array([c[5] for c in titles])
        score = popularity / (popularity.max() or 1) + 0.25 * quality
    if recent:  # what came out while they were away counts more than what they could have seen
        bonus = 0.3 if segment == QUIET else 0.12
        score = score + np.array([bonus if c[0] in recent else 0 for c in titles])

    chosen, per_seed_count = [], Counter()
    for n in np.argsort(-score, kind="stable"):
        seed = seeds[closest[n]] if closest is not None else None
        if seed is not None:
            if len(seeds) > 2 and per_seed_count[seed.id] >= 2:
                continue  # not five times the same kind of film
            per_seed_count[seed.id] += 1
        chosen.append((titles[n][0], seed if seed is not None and seed.id in liked else None))
        if len(chosen) == k:
            break
    display = Title.objects.in_bulk([i for i, _ in chosen])
    return [{"title": display[i], "because": because} for i, because in chosen if i in display]


# ---------- the email ----------

def title_path(title):
    return f"/{'movies' if title.type == Title.MOVIE else 'tv'}/{title.id}"


def button_path(segment):
    return "/taste" if segment == NEW else "/"


def build_email(campaign, user, segment, variant, picks, lang, token=None):
    """(subject, text, html, headers). token None: a test, with plain links."""
    base = settings.SITE_URL.rstrip("/")

    def link(n, path):
        return f"{base}/api/mail/go/{token}/{n}/" if token else f"{base}{path}"

    names = title_names([p["title"].id for p in picks] + [p["because"].id for p in picks if p["because"]], lang)
    items = [{
        "name": names.get(p["title"].id) or p["title"].title,
        "year": p["title"].release_year,
        "because": (names.get(p["because"].id) or p["because"].title) if p["because"] else "",
        "poster": (p["title"].poster or "").replace("/t/p/original/", "/t/p/w185/"),
        "link": link(n, title_path(p["title"])),
    } for n, p in enumerate(picks, 1)]
    with language_of(lang):
        month = formats.date_format(campaign.month, "F")
        if variant == MailSend.TITLES:
            subject = gettext("%(title)s and other picks for you") % {"title": items[0]["name"]}
        else:
            subject = gettext("Your picks for %(month)s") % {"month": month}
        context = {
            "company_name": COMPANY_NAME, "support_email": settings.SUPPORT_EMAIL, "site_url": base,
            "lang": lang, "text_dir": "rtl" if lang in RTL_LANGUAGES else "ltr",
            "user": user, "segment": segment, "month": month, "items": items,
            "button_url": link(0, button_path(segment)),
            "unsubscribe_url": f"{base}/unsubscribe/{token or 'test'}",
            "postal_address": settings.CAMPAIGN_POSTAL_ADDRESS,
        }
        html = render_to_string("emails/monthly.html", context)
        text = render_to_string("emails/monthly.txt", context).strip() + "\n"
    headers = {"X-Mailin-Tag": campaign.tag}  # Brevo's statistics, for this campaign only
    if token:  # the "Unsubscribe" button of Gmail, Apple Mail, Yahoo (RFC 8058)
        headers["List-Unsubscribe"] = f"<{base}/api/mail/unsubscribe/{token}/>"
        headers["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    return " ".join(subject.split()), text, html, headers


def connection():
    if "smtp" in settings.EMAIL_BACKEND and not (
        settings.BREVO_SMTP_USER and settings.BREVO_SMTP_PASSWORD and settings.CAMPAIGN_FROM_EMAIL
    ):
        raise NotConfigured(
            "BREVO_SMTP_USER, BREVO_SMTP_PASSWORD and CAMPAIGN_FROM_EMAIL must be set in backend/.env: nothing sent.")
    return get_connection(
        host=settings.BREVO_SMTP_HOST, port=settings.BREVO_SMTP_PORT, username=settings.BREVO_SMTP_USER,
        password=settings.BREVO_SMTP_PASSWORD, use_tls=True, use_ssl=False, timeout=30,
    )


def _message(conn, to, subject, text, html, headers):
    msg = EmailMultiAlternatives(subject, text, settings.CAMPAIGN_FROM_EMAIL or None, [to], connection=conn, headers=headers)
    msg.attach_alternative(html, "text/html")
    return msg


# ---------- the two subjects ----------

def winning_variant(campaign):
    """The subject clicked clearly more (95 % sure), once each went to 100 people. None: no winner yet."""
    counts = {
        v: (sent, clicked) for v, sent, clicked in campaign.sends.filter(status=MailSend.SENT).order_by()
        .values_list("variant").annotate(n=Count("id"), clicked=Count("clicked_at"))
    }
    (na, ca), (nb, cb) = counts.get(MailSend.TITLES, (0, 0)), counts.get(MailSend.MONTH, (0, 0))
    if min(na, nb) < 100:
        return None
    p = (ca + cb) / (na + nb)
    if not 0 < p < 1:
        return None
    z = (ca / na - cb / nb) / math.sqrt(p * (1 - p) * (1 / na + 1 / nb))
    if abs(z) < 1.96:
        return None
    return MailSend.TITLES if z > 0 else MailSend.MONTH


# ---------- the safety stop ----------

def brevo_report(campaign):
    """Brevo's numbers for this campaign, or None (no API key, nothing to look at yet, no answer)."""
    if not settings.BREVO_API_KEY or not campaign.approved_at:
        return None
    start = timezone.localdate(campaign.approved_at)
    if campaign.resumed_at:  # someone looked and went on: only what happened since
        start = timezone.localdate(campaign.resumed_at) + timedelta(days=1)
    today = timezone.localdate()
    if start > today:
        return None
    try:
        r = requests.get(BREVO_REPORT_URL, timeout=20, headers={"api-key": settings.BREVO_API_KEY}, params={
            "startDate": start.isoformat(), "endDate": today.isoformat(), "tag": campaign.tag,
        })
        r.raise_for_status()
        return r.json()
    except (requests.RequestException, ValueError) as exc:
        log.warning("monthly email: Brevo statistics unavailable: %s", exc)
        return None


def stop_reason(campaign, report=None):
    """Why the campaign must pause ("" = it goes on)."""
    sends = campaign.sends.exclude(status=MailSend.SENDING)
    if campaign.resumed_at:
        sends = sends.filter(sent_at__gt=campaign.resumed_at)
    tried = sends.count()
    if tried >= MIN_TO_JUDGE:
        refused = sends.filter(status=MailSend.FAILED).count()
        left = sends.filter(unsubscribed_at__isnull=False).count()
        if refused / tried > MAX_REFUSED:
            return f"{refused} addresses refused out of {tried}"
        if left / tried > MAX_UNSUBSCRIBED:
            return f"{left} people unsubscribed out of {tried}"
    asked = (report or {}).get("requests") or 0
    if asked >= MIN_TO_JUDGE:
        bounced, spam = report.get("hardBounces") or 0, report.get("spamReports") or 0
        if bounced / asked > MAX_BOUNCED:
            return f"{bounced} addresses don't exist (bounces) out of {asked}"
        if spam / asked > MAX_SPAM:
            return f"{spam} people reported it as spam out of {asked}"
    return ""


# ---------- sending ----------

_QUOTA_RE = re.compile(r"limit|quota|credit|too many", re.I)


def sent_last_day(now):
    return MailSend.objects.filter(sent_at__gt=now - timedelta(hours=23)).count()


def send_batch(campaign, now=None):
    """Today's emails. -> {"sent", "failed", "left", "stopped"}"""
    now = now or timezone.now()
    allowance = settings.CAMPAIGN_DAILY_LIMIT - sent_last_day(now)
    people = recipients(campaign, now)
    result = {"sent": 0, "failed": 0, "left": len(people), "stopped": ""}
    if allowance <= 0 or not people:
        return result

    recent, winner, errors = recent_ids(now), winning_variant(campaign), 0
    variants = [MailSend.TITLES, MailSend.MONTH]
    turn = campaign.sends.count()
    conn = connection()
    conn.open()
    try:
        for user, segment in people:
            if result["sent"] + result["failed"] >= allowance:
                break
            # the account may have unsubscribed since the list was read
            if not User.objects.filter(id=user.id, monthly_email=True, is_active=True).exists():
                result["left"] -= 1
                continue
            profile = profile_for(user)
            picks = pick_titles(user, profile, segment, recent)
            if not picks:
                result["left"] -= 1
                continue
            lang = to_app_language(profile.language_preference if profile else None, "en")
            variant = winner or variants[turn % 2]
            turn += 1
            # saved before it leaves: after a crash in between, nobody gets it twice
            send = MailSend.objects.create(
                campaign=campaign, user=user, segment=segment, variant=variant, language=lang,
                titles=[p["title"].id for p in picks], sent_at=timezone.now(),
            )
            subject, text, html, headers = build_email(campaign, user, segment, variant, picks, lang, send.token)
            try:
                _message(conn, user.email, subject, text, html, headers).send()
            except smtplib.SMTPRecipientsRefused as exc:
                code, reason = next(iter(exc.recipients.values()), (0, b""))
                reason = reason.decode(errors="replace") if isinstance(reason, bytes) else str(reason)
                if code < 500 or _QUOTA_RE.search(reason):  # not this address: Brevo says wait
                    send.delete()
                    result["stopped"] = f"Brevo: {code} {reason}"[:300]
                    break
                send.status, send.error = MailSend.FAILED, f"{code} {reason}"[:300]
                send.save(update_fields=["status", "error"])
                result["failed"] += 1
                result["left"] -= 1
                continue
            except (smtplib.SMTPException, OSError) as exc:
                send.delete()  # not accepted: tried again on the next run
                errors += 1
                if isinstance(exc, smtplib.SMTPResponseException) and _QUOTA_RE.search(str(exc)):
                    result["stopped"] = str(exc)[:300]
                    break
                if errors >= MAX_ERRORS_IN_A_ROW:
                    result["stopped"] = f"{errors} errors in a row, the last one: {exc}"[:300]
                    break
                conn.close()
                conn.open()
                continue
            errors = 0
            send.status = MailSend.SENT
            send.save(update_fields=["status"])
            result["sent"] += 1
            result["left"] -= 1
    finally:
        conn.close()
    return result


def send_tests(campaign, addresses):
    """Every version of the email to each address, with plain links. -> how many were sent"""
    recent, sent = recent_ids(timezone.now()), 0
    conn = connection()
    conn.open()
    try:
        for address in addresses:
            user = User.objects.filter(email=address).first() or User(email=address, name="")
            profile = profile_for(user) if user.created_at else None
            lang = to_app_language(profile.language_preference if profile else None, "en")
            for segment, variant in ((ACTIVE, MailSend.TITLES), (QUIET, MailSend.MONTH), (NEW, MailSend.MONTH)):
                picks = pick_titles(user, profile if segment != NEW else None, segment, recent)
                if not picks:
                    continue
                subject, text, html, headers = build_email(campaign, user, segment, variant, picks, lang)
                label = dict(MailSend.SEGMENTS)[segment]
                _message(conn, address, f"[Test: {label}] {subject}", text, html, headers).send()
                sent += 1
    finally:
        conn.close()
    return sent


# ---------- results ----------

def results(campaign):
    sends = campaign.sends.filter(status=MailSend.SENT)

    def line(label, qs):
        n = qs.count()
        clicked = qs.filter(clicked_at__isnull=False).count()
        left = qs.filter(unsubscribed_at__isnull=False).count()
        rate = f"{100 * clicked / n:.1f} %" if n else "-"
        return f"{label}: {n} sent, {clicked} clicked ({rate}), {left} unsubscribed"

    lines = [line("All", sends)]
    lines += [line(f"  {label}", sends.filter(segment=key)) for key, label in MailSend.SEGMENTS]
    lines += [line(f"  Subject with {label}", sends.filter(variant=key)) for key, label in MailSend.VARIANTS]
    lines.append(f"Refused addresses: {campaign.sends.filter(status=MailSend.FAILED).count()}")
    return "\n".join(lines)
