from pathlib import Path
from datetime import timedelta
import os

import environ
from corsheaders.defaults import default_headers as default_cors_headers

BASE_DIR = Path(__file__).resolve().parent.parent

# ---- ENV ----
env = environ.Env(
    DEBUG=(bool, False),
)
# charge le fichier .env si présent (dev)
environ.Env.read_env(os.path.join(BASE_DIR, ".env"))

# ---- Core ----
SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)

# The site's domain, in ONE place: /opt/taurus/.env (docker compose passes it to nginx, the
# frontend build and here). The hosts, origins and links below follow it unless set on their
# own in backend/.env. docs/CONFIG.md says how to change it.
SITE_DOMAIN = env("SITE_DOMAIN", default="").strip().lower()
_SITE_ORIGINS = [f"https://{SITE_DOMAIN}", f"https://www.{SITE_DOMAIN}"] if SITE_DOMAIN else []

ALLOWED_HOSTS = env.list(
    "DJANGO_ALLOWED_HOSTS",
    # "backend": the other containers' address for it
    default=([SITE_DOMAIN, f"www.{SITE_DOMAIN}"] if SITE_DOMAIN else []) + ["localhost", "127.0.0.1", "backend"],
)

# ---- Apps ----
INSTALLED_APPS = [
    "corsheaders",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",  # admin dashboard numbers / "3 minutes ago"

    "rest_framework",
    "rest_framework.authtoken",

    "users.apps.UsersConfig",
    "reco",

    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
]

# sslserver: seulement en dev
if DEBUG:
    INSTALLED_APPS.append("sslserver")

# ---- Middleware ----
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    # the request's language (Accept-Language sent by the app): messages, emails, catalog texts
    "django.middleware.locale.LocaleMiddleware",

    "corsheaders.middleware.CorsMiddleware",

    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",

    # ton middleware custom
    "users.middleware.AdminBlockMiddleware",
]

ROOT_URLCONF = "streaming_backend.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "streaming_backend.wsgi.application"

# ---- DB (MySQL) ----
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": env("DB_NAME", default="user_data_db"),
        "USER": env("DB_USER", default="root"),
        "PASSWORD": env("DB_PASSWORD", default=""),
        "HOST": env("DB_HOST", default="localhost"),
        "PORT": env("DB_PORT", default="3306"),
        # the tables are utf8mb4; Django's default connection charset ("utf8" = 3 bytes) refused
        # 4-byte characters (emoji, rare CJK) in TMDB texts: "Incorrect string value"
        "OPTIONS": {"charset": "utf8mb4"},
    }
}

# ---- Auth ----
AUTH_USER_MODEL = "users.User"

# ---- REST / JWT ----
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
    "DEFAULT_PAGINATION_CLASS": "users.pagination.StandardResultsSetPagination",
    # JSON + titles / synopses in the request's language (users/localize.py)
    "DEFAULT_RENDERER_CLASSES": (
        "users.localize.LocalizedJSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ),
    # rate limits for login / register / password reset (see users/throttles.py)
    "DEFAULT_THROTTLE_RATES": {
        "auth": env("THROTTLE_AUTH_RATE", default="10/min"),
        "password_reset": env("THROTTLE_PASSWORD_RESET_RATE", default="5/hour"),
        "import": env("THROTTLE_IMPORT_RATE", default="20/hour"),  # history imports (reco/imports.py)
        "visit": env("THROTTLE_VISIT_RATE", default="120/min"),  # page views / pings (reco/visits.py)
        "report": env("THROTTLE_REPORT_RATE", default="30/hour"),  # "Playback problem?" (reco/problems.py)
        "trial": env("THROTTLE_TRIAL_RATE", default="60/min"),  # "Try without an account" (reco/trial.py)
    },
    # nginx sits in front: take the client IP from the last X-Forwarded-For hop
    "NUM_PROXIES": env.int("NUM_PROXIES", default=1),
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=180),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=14),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "AUTH_TOKEN_CLASSES": ("rest_framework_simplejwt.tokens.AccessToken",),
    "ALGORITHM": "HS256",
    "SIGNING_KEY": SECRET_KEY,
}

# ---- Admin URL (cachée) ----
ADMINADMIN_URL = env("ADMINADMIN_URL", default="super-admin-7b0e/")

# ---- CORS / CSRF ----
# ex: http://localhost:3000 en dev, et ton domaine en prod
CORS_ALLOWED_ORIGINS = env.list(
    "CORS_ALLOWED_ORIGINS",
    default=_SITE_ORIGINS or ["http://localhost:3000"],
)
CORS_ALLOW_CREDENTIALS = env.bool("CORS_ALLOW_CREDENTIALS", default=True)
CORS_ALLOW_ALL_ORIGINS = env.bool("CORS_ALLOW_ALL_ORIGINS", default=False)
# X-Profile-Id: active profile, used to apply its age limit (users/maturity.py)
CORS_ALLOW_HEADERS = (*default_cors_headers, "x-profile-id", "x-original-content")

CSRF_TRUSTED_ORIGINS = env.list(
    "CSRF_TRUSTED_ORIGINS",
    default=_SITE_ORIGINS or ["http://localhost:3000"],
)

# Base of the links in emails (password reset, email change, new episodes): ONE address.
# If a list was pasted here (like CORS_ALLOWED_ORIGINS), the first one is used: the whole
# list in front of a link made every email link unusable.
FRONTEND_URL = env("FRONTEND_URL", default=(_SITE_ORIGINS or ["http://localhost:3000"])[0]).split(",")[0].strip().rstrip("/")

# ---- SEO (users/seo.py): page shells with per-title tags, sitemaps ----
# Public address of the site in canonical / hreflang / sitemap links
SITE_URL = env("SITE_URL", default=FRONTEND_URL).rstrip("/")

# where the trailer preview clips are served from (trailer-worker/ uploads them there)
BUNNY_CDN_BASE = env("BUNNY_CDN_BASE", default="https://zuvo-movies-cdn.b-cdn.net").rstrip("/")
# Where the frontend's index.html is read from (the frontend container in docker compose),
# or a file path instead (FRONTEND_INDEX_FILE, e.g. frontend/build/index.html for a local run)
FRONTEND_INDEX_URL = env("FRONTEND_INDEX_URL", default="http://frontend/index.html")
FRONTEND_INDEX_FILE = env("FRONTEND_INDEX_FILE", default="")

# ---- Email ----
EMAIL_BACKEND = env(
    "EMAIL_BACKEND",
    default="django.core.mail.backends.smtp.EmailBackend",
)
EMAIL_HOST = env("EMAIL_HOST", default="smtp.gmail.com")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default=EMAIL_HOST_USER or "webmaster@localhost")
SUPPORT_EMAIL = env("SUPPORT_EMAIL", default=DEFAULT_FROM_EMAIL)

# ---- The monthly email (reco/campaigns.py): Brevo, never the account above ----
BREVO_SMTP_HOST = env("BREVO_SMTP_HOST", default="smtp-relay.brevo.com")
BREVO_SMTP_PORT = env.int("BREVO_SMTP_PORT", default=587)
BREVO_SMTP_USER = env("BREVO_SMTP_USER", default="")
BREVO_SMTP_PASSWORD = env("BREVO_SMTP_PASSWORD", default="")  # xsmtpsib-...
BREVO_API_KEY = env("BREVO_API_KEY", default="")  # xkeysib-..., optional: bounces and spam complaints
CAMPAIGN_FROM_EMAIL = env("CAMPAIGN_FROM_EMAIL", default="")  # "Taurus <someone@the domain Brevo knows>"
CAMPAIGN_POSTAL_ADDRESS = env("CAMPAIGN_POSTAL_ADDRESS", default="")  # at the bottom of the email
# Brevo's free plan: 300 a day, a few kept for the tests
CAMPAIGN_DAILY_LIMIT = env.int("CAMPAIGN_DAILY_LIMIT", default=290)

# ---- Billing (local, no payment provider yet) ----
PREMIUM_PRICE = env("PREMIUM_PRICE", default="9.99")
PREMIUM_CURRENCY = env("PREMIUM_CURRENCY", default="USD")

# ---- Password validation ----
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ---- i18n ----
# The app's languages (users/i18n.py, frontend src/i18n). The client sends its language as
# Accept-Language; LocaleMiddleware activates it. Messages: locale/<lang>/LC_MESSAGES/django.po
# (python manage.py makemessages -a / compilemessages). Catalog texts: users/localize.py.
LANGUAGE_CODE = "en"
LANGUAGES = [
    ("en", "English"),
    ("fr", "Français"),
    ("es", "Español"),
    ("de", "Deutsch"),
    ("it", "Italiano"),
    ("ja", "日本語"),
    ("zh-hans", "中文"),
    ("hi", "हिन्दी"),
    ("pt-br", "Português"),
    ("ru", "Русский"),
    ("bn", "বাংলা"),
    ("ar", "العربية"),
    ("ur", "اردو"),
]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# ---- Static ----
# "/static/" is already used by the React build, so Django's files live elsewhere
STATIC_URL = env("STATIC_URL", default="django-static/")
STATIC_ROOT = env("STATIC_ROOT", default=str(BASE_DIR / "staticfiles"))

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGGING = {
  "version": 1,
  "disable_existing_loggers": False,
  "handlers": {"console": {"class": "logging.StreamHandler"}},
  "root": {"handlers": ["console"], "level": "INFO"},
  "loggers": {
    # adapte le chemin python du module où est ce views.py
    "reco": {"handlers": ["console"], "level": "INFO", "propagate": False},
  },
}


# ---- Security hardening (prod) ----
# Active seulement si DEBUG=False
if not DEBUG:
    SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=True)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

    SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=31536000)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True

    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"
    X_FRAME_OPTIONS = "DENY"

    # si tu es derrière un reverse proxy (nginx)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# ---------- AI budget (reco/ai_budget.py, roadmap 8.9): at most US$5 a month for all Claude use ----------
AI_MONTHLY_BUDGET_USD = env.float("AI_MONTHLY_BUDGET_USD", default=5.0)
AI_JOBS_MONTHLY_BUDGET_USD = env.float("AI_JOBS_MONTHLY_BUDGET_USD", default=1.0)  # background jobs (tags of new titles...)
AI_FEATURE_CAPS = {  # user-triggered features: (US$ a day for the whole site, calls a day per user)
    "recap": (env.float("AI_RECAP_DAILY_USD", default=0.05), env.int("AI_RECAP_PER_USER_DAY", default=3)),
    # "Ask Taurus" (reco/ask.py): messages, not conversations (~3 short conversations a day)
    "ask": (env.float("AI_ASK_DAILY_USD", default=0.05), env.int("AI_ASK_PER_USER_DAY", default=12)),
}
# end-to-end tests only (e2e/playwright.config.js): AI features answer from a scripted fake, never the API
AI_FAKE = env.bool("AI_FAKE", default=False)
AI_BUDGET_EXEMPT_UNTIL = env("AI_BUDGET_EXEMPT_UNTIL", default="2026-11-30")  # the catalog's first tagging isn't counted

# A/B tests (reco/experiments.py, roadmap 8.7): name -> end date (yyyy-mm-dd, "" = off). Until then,
# half the profiles keep the old way; after it, everyone gets the AI feature.
AI_EXPERIMENTS = {
    "pick_moods": env("EXPERIMENT_PICK_MOODS_UNTIL", default="2026-12-31"),  # moods: AI tags vs genres
}
