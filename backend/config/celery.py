"""Celery application for Musicify.

The Celery worker and beat scheduler are started with::

    celery -A config worker -l info
    celery -A config beat -l info
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("musicify")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
