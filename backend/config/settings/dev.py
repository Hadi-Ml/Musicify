"""Local development settings (Docker Compose default)."""

from .base import *  # noqa: F403,F401

DEBUG = True
ALLOWED_HOSTS = ["*"]

# Optional SQLite fallback so the backend can boot without Postgres:
#   DATABASE_URL=sqlite:///db.sqlite3 python manage.py runserver
