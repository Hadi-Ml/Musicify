import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts.constants import AccountStatus
from apps.accounts.models import Account, Admin
from apps.catalog.models import Song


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
def song(db, user):
    return Song.objects.create(
        owner=user,
        title="Test Song",
        source_type=Song.SourceType.UPLOADED_FILE,
    )
