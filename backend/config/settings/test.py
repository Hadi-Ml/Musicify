"""Test settings: SQLite + in-memory cache/email, no external services."""

from .base import *  # noqa: F403,F401

DEBUG = False
SECRET_KEY = "test-only-secret-key-that-is-long-enough-for-hs256"
SIMPLE_JWT = {**SIMPLE_JWT, "SIGNING_KEY": SECRET_KEY}  # noqa: F405
ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
}

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# Throttling must not interfere with functional tests.
REST_FRAMEWORK = {
    **REST_FRAMEWORK,  # noqa: F405
    "DEFAULT_THROTTLE_RATES": {
        scope: "100000/min"
        for scope in (
            "anon",
            "user",
            "login",
            "register",
            "google",
            "token_refresh",
            "password_reset",
            "dj_rest_auth",
            "spotify_import",
            "upload",
            "lyrics_write",
        )
    },
}

# Deterministic tests: only LRCLIB, no network retries, imports enabled.
LYRICS_PROVIDER_ORDER = ["lrclib"]
LYRICS_HTTP_TIMEOUT = 1
SPOTIFY_IMPORT_ENABLED = True
SPOTIFY_IMPORT_REQUIRE_QUOTA = False
SPOTIFY_IMPORT_DAILY_LIMIT = 1000

# Genre enrichment calls a public API; tests stub the lookup instead.
GENRE_LOOKUP_ENABLED = False

# Deterministic Google configuration for tests.
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APP": {"client_id": "test-client-id", "secret": "test-secret", "key": ""},
        "SCOPE": ["profile", "email"],
    }
}
