from django.core.cache import cache
import pytest
from rest_framework.test import APIClient

from apps.accounts.constants import AccountStatus
from apps.accounts.models import Account, Admin
from apps.catalog.models import Track


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(db):
    return Account.objects.create_user(
        email="user@example.com",
        password="Passw0rd!123",
        display_name="Test User",
        status=AccountStatus.ACTIVE,
        email_verified=True,
    )


@pytest.fixture
def other_user(db):
    return Account.objects.create_user(
        email="other@example.com",
        password="Passw0rd!123",
        display_name="Other User",
        status=AccountStatus.ACTIVE,
        email_verified=True,
    )


@pytest.fixture
def admin_user(db):
    return Admin.objects.create_user(
        email="admin@example.com",
        password="Passw0rd!123",
        display_name="Admin User",
    )


@pytest.fixture
def track(db, user):
    return Track.objects.create(
        created_by=user,
        title="Test Track",
        source_type=Track.SourceType.UPLOADED_FILE,
    )


@pytest.fixture
def song(track):
    """Backwards-compatible alias while tests migrate to ``track``."""
    return track
