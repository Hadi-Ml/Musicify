"""Local development settings (Docker Compose default)."""

from .base import *  # noqa: F403,F401

DEBUG = True
ALLOWED_HOSTS = ["*"]

# Imports are free and quota-exempt in local development: there is no public
# exposure and no moderation story to protect. Production defaults stay off.
SPOTIFY_IMPORT_ENABLED = True
SPOTIFY_IMPORT_REQUIRE_QUOTA = False

# Local development has no mail catcher; registration should still be usable.
ACCOUNT_EMAIL_VERIFICATION = "none"

# Optional SQLite fallback so the backend can boot without Postgres:
#   DATABASE_URL=sqlite:///db.sqlite3 python manage.py runserver
