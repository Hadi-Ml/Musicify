"""Base Django settings shared by every environment.

Everything that differs between machines is read from the environment (or the
project-root ``.env`` file) so no secrets are committed.
"""

from datetime import timedelta
from pathlib import Path
import os

import environ

# backend/
BASE_DIR = Path(__file__).resolve().parent.parent.parent
# project root (contains docker-compose.yml and .env)
PROJECT_ROOT = BASE_DIR.parent

env = environ.Env()
environ.Env.read_env(PROJECT_ROOT / ".env", overwrite=False)

# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------
SECRET_KEY = env("DJANGO_SECRET_KEY", default="dev-insecure-change-me")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list(
    "DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1", "web"]
)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.sites",
    "django.contrib.staticfiles",
    # Third party
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "django_filters",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "dj_rest_auth",
    "dj_rest_auth.registration",
    # Local
    "apps.core",
    "apps.accounts",
    "apps.catalog",
    "apps.lyrics",
    "apps.moderation",
    "apps.analytics",
    "apps.ingest",
    "allauth.socialaccount.providers.github",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
DATABASES = {
    "default": env.db(
        "DATABASE_URL",
        default="postgresql://musicify:musicify@db:5432/musicify",
    )
}
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True

# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.Account"

AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

SITE_ID = env.int("SITE_ID", default=1)

# ---------------------------------------------------------------------------
# Internationalisation
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = env("DJANGO_TIME_ZONE", default="UTC")
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static & media
# ---------------------------------------------------------------------------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Django REST Framework
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    # The SPA authenticates exclusively with JWTs. SessionAuthentication would
    # make any leftover Django session cookie trigger DRF's CSRF check on API
    # POSTs (including login), producing "CSRF token missing" failures.
    "DEFAULT_AUTHENTICATION_CLASSES": ("apps.accounts.authentication.MediaJWTAuthentication",),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    "DEFAULT_FILTER_BACKENDS": (
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ),
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": env.int("API_PAGE_SIZE", default=20),
    "DEFAULT_THROTTLE_CLASSES": ("rest_framework.throttling.ScopedRateThrottle",),
    "DEFAULT_THROTTLE_RATES": {
        "anon": env("THROTTLE_ANON", default="60/min"),
        "user": env("THROTTLE_USER", default="1000/hour"),
        "login": env("THROTTLE_LOGIN", default="10/min"),
        "register": env("THROTTLE_REGISTER", default="5/hour"),
        "google": env("THROTTLE_GOOGLE", default="20/min"),
        "github": env("THROTTLE_GITHUB", default="20/min"),
        "token_refresh": env("THROTTLE_TOKEN_REFRESH", default="30/min"),
        "password_reset": env("THROTTLE_PASSWORD_RESET", default="5/hour"),
        "dj_rest_auth": env("THROTTLE_DJ_REST_AUTH", default="60/min"),
        "spotify_import": env("THROTTLE_SPOTIFY_IMPORT", default="10/hour"),
        "upload": env("THROTTLE_UPLOAD", default="30/hour"),
        "lyrics_write": env("THROTTLE_LYRICS_WRITE", default="120/hour"),
    },
}

# ---------------------------------------------------------------------------
# SimpleJWT / dj-rest-auth
# ---------------------------------------------------------------------------
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(
        minutes=env.int("JWT_ACCESS_TOKEN_LIFETIME_MINUTES", default=15)
    ),
    "REFRESH_TOKEN_LIFETIME": timedelta(
        days=env.int("JWT_REFRESH_TOKEN_LIFETIME_DAYS", default=7)
    ),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "ALGORITHM": "HS256",
    "SIGNING_KEY": env("JWT_SIGNING_KEY", default=SECRET_KEY),
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

REST_AUTH = {
    "USE_JWT": True,
    "JWT_AUTH_COOKIE": None,
    "JWT_AUTH_REFRESH_COOKIE": None,
    "JWT_AUTH_HTTPONLY": False,
    "JWT_AUTH_RETURN_EXPIRATION": True,
    "SESSION_LOGIN": False,
    "TOKEN_MODEL": None,
    "USER_DETAILS_SERIALIZER": "apps.accounts.serializers.AccountSerializer",
    "LOGIN_SERIALIZER": "apps.accounts.serializers.LoginSerializer",
    "REGISTER_SERIALIZER": "apps.accounts.serializers.RegisterSerializer",
}

# ---------------------------------------------------------------------------
# allauth (email/password + Google OAuth)
# ---------------------------------------------------------------------------
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS = env.int(
    "EMAIL_CONFIRMATION_EXPIRE_DAYS", default=3
)
ACCOUNT_EMAIL_SUBJECT_PREFIX = "[Musicify] "
ACCOUNT_ADAPTER = "apps.accounts.adapters.AccountAdapter"
ACCOUNT_DEFAULT_HTTP_PROTOCOL = env("ACCOUNT_DEFAULT_HTTP_PROTOCOL", default="http")
LOGIN_REDIRECT_URL = env("FRONTEND_URL", default="http://localhost:5173")
ACCOUNT_LOGOUT_REDIRECT_URL = LOGIN_REDIRECT_URL

SOCIALACCOUNT_ADAPTER = "apps.accounts.adapters.SocialAccountAdapter"
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_QUERY_EMAIL = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True
SOCIALACCOUNT_STORE_TOKENS = False
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APP": {
            "client_id": env("GOOGLE_CLIENT_ID", default=""),
            "secret": env("GOOGLE_CLIENT_SECRET", default=""),
            "key": "",
        },
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {"access_type": "online"},
        "OAUTH_PKCE_ENABLED": True,
    },
    "github": {
        "APP": {
            "client_id": env("GITHUB_CLIENT_ID", default=""),
            "secret": env("GITHUB_CLIENT_SECRET", default=""),
            "key": "",
        },
        "SCOPE": ["user:email"],
    },
}
GOOGLE_OAUTH_CALLBACK_URL = env(
    "GOOGLE_OAUTH_CALLBACK_URL",
    default="http://localhost:5173/auth/google/callback",
)

GITHUB_OAUTH_CALLBACK_URL = env(
    "GITHUB_OAUTH_CALLBACK_URL",
    default="http://localhost:5173/auth/github/callback",
)


# ---------------------------------------------------------------------------
# Login lockout policy (enforced in apps.accounts.serializers)
# ---------------------------------------------------------------------------
MAX_FAILED_LOGIN_ATTEMPTS = env.int("MAX_FAILED_LOGIN_ATTEMPTS", default=5)
LOGIN_LOCKOUT_MINUTES = env.int("LOGIN_LOCKOUT_MINUTES", default=15)

# ---------------------------------------------------------------------------
# CORS / frontend
# ---------------------------------------------------------------------------
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:5173")
CORS_ALLOWED_ORIGINS = env.list(
    "CORS_ALLOWED_ORIGINS", default=[FRONTEND_URL]
)
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = env.list(
    "CSRF_TRUSTED_ORIGINS", default=["http://localhost:8000"]
)

# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------
EMAIL_BACKEND = env(
    "EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend"
)
EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="no-reply@musicify.local")

# ---------------------------------------------------------------------------
# Cache (Redis) & Celery
# ---------------------------------------------------------------------------
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": env("CACHE_URL", default="redis://redis:6379/1"),
        "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
        "TIMEOUT": 300,
    }
}

# The public discovery feed is global; one Redis entry serves every visitor.
HOME_FEED_CACHE_SECONDS = env.int("HOME_FEED_CACHE_SECONDS", default=600)

CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://redis:6379/0")
CELERY_RESULT_BACKEND = env(
    "CELERY_RESULT_BACKEND", default="redis://redis:6379/0"
)
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE
CELERY_ENABLE_UTC = True
CELERY_TASK_TRACK_STARTED = True
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
# Phase 4 will register the recommendation batch here.
CELERY_BEAT_SCHEDULE: dict[str, dict] = {
    # Keep the public home payload hot so a visitor never pays for the rebuild.
    "warm-home-feed": {
        "task": "apps.catalog.tasks.warm_home_feed",
        "schedule": 300.0,
    },
}

# ---------------------------------------------------------------------------
# Lyrics collection & audio embedding
# ---------------------------------------------------------------------------
# Ordered provider chain. ``lrclib`` is primary; ``kugou`` adds word-level KRC
# when LRCLIB has no match. ``lyricsplus``/``betterlyrics`` are documented
# stubs: one has a dead endpoint, the other sits behind a captcha.
LYRICS_PROVIDER_ORDER = env.list(
    "LYRICS_PROVIDER_ORDER", default=["lrclib", "kugou"]
)
LYRICS_HTTP_TIMEOUT = env.int("LYRICS_HTTP_TIMEOUT", default=6)
# 7 days for hits, 1 hour for "no lyrics" answers.
LYRICS_CACHE_TTL = env.int("LYRICS_CACHE_TTL", default=604800)
LYRICS_NEGATIVE_TTL = env.int("LYRICS_NEGATIVE_TTL", default=3600)
LYRICS_USER_AGENT = env(
    "LYRICS_USER_AGENT", default="Musicify/0.2 (+https://musicify.local)"
)
KUGOU_ENABLED = env.bool("KUGOU_ENABLED", default=True)
# Persistent cross-user cache freshness; stale entries are still served.
LYRICS_DB_CACHE_TTL_DAYS = env.int("LYRICS_DB_CACHE_TTL_DAYS", default=30)
LYRICS_CACHE_VERSION = env("LYRICS_CACHE_VERSION", default="v1")
# Upload limits (content-length and quota are enforced separately).
MAX_UPLOAD_MB = env.int("MAX_UPLOAD_MB", default=100)
# Uploaded tracks are unlisted by default; Spotify imports are public.
DEFAULT_UPLOAD_VISIBILITY = env("DEFAULT_UPLOAD_VISIBILITY", default="unlisted")
# Read-only share links expire after this many days (0 = never).
SHARE_LINK_TTL_DAYS = env.int("SHARE_LINK_TTL_DAYS", default=30)

# ---------------------------------------------------------------------------
# Spotify import (Sunnify CLI)
# ---------------------------------------------------------------------------
# Off by default. Enabling this makes the API download Spotify audio on behalf
# of users, which carries copyright exposure for the operator. Read the
# disclaimer in docs/phase-2-report.md before turning it on.
SPOTIFY_IMPORT_ENABLED = env.bool("SPOTIFY_IMPORT_ENABLED", default=False)
# When false, imports do not debit Account.upload_quota_mb.
SPOTIFY_IMPORT_REQUIRE_QUOTA = env.bool(
    "SPOTIFY_IMPORT_REQUIRE_QUOTA", default=True
)
SPOTIFY_IMPORT_DAILY_LIMIT = env.int("SPOTIFY_IMPORT_DAILY_LIMIT", default=3)
# ``sunnify`` must be on PATH, or point this at the binary directly.
SUNNIFY_BIN = env("SUNNIFY_BIN", default="sunnify")
SUNNIFY_COOKIES_FILE = env("SUNNIFY_COOKIES_FILE", default="")
# Hard cap for one Sunnify download run. Without this a stuck yt-dlp/ffmpeg
# process can hold a Celery worker (and the queued import) forever.
SUNNIFY_DOWNLOAD_TIMEOUT = env.int("SUNNIFY_DOWNLOAD_TIMEOUT", default=1800)
# Destination root for imported audio. Defaults to MEDIA_ROOT/imports.
SUNNIFY_OUTPUT_ROOT = env("SUNNIFY_OUTPUT_ROOT", default="")
# Owner attributed to imported songs (created on demand).
SPOTIFY_IMPORT_OWNER_EMAIL = env(
    "SPOTIFY_IMPORT_OWNER_EMAIL", default="system@musicify.local"
)

# ---------------------------------------------------------------------------
# Genre enrichment
# ---------------------------------------------------------------------------
# Deezer's public API is keyless. It is used only as a best-effort fill after
# upload/import; manual and embedded (ID3 TCON) genres always win.
GENRE_LOOKUP_ENABLED = env.bool("GENRE_LOOKUP_ENABLED", default=True)
GENRE_LOOKUP_TIMEOUT = env.int("GENRE_LOOKUP_TIMEOUT", default=5)
GENRE_LOOKUP_CACHE_SECONDS = env.int(
    "GENRE_LOOKUP_CACHE_SECONDS", default=60 * 60 * 24 * 30
)
GENRE_LOOKUP_NEGATIVE_CACHE_SECONDS = env.int(
    "GENRE_LOOKUP_NEGATIVE_CACHE_SECONDS", default=60 * 60 * 24
)
GENRE_LOOKUP_USER_AGENT = env(
    "GENRE_LOOKUP_USER_AGENT", default="Musicify/0.1 (+https://musicify.local)"
)

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "[{levelname}] {asctime} {name}: {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
    },
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
}
