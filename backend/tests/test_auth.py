import re
from unittest.mock import patch

import pytest
from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.core import mail
from django.test import override_settings
from django.utils import timezone
from dj_rest_auth.registration.serializers import SocialLoginSerializer
from rest_framework.test import APIClient

from apps.accounts.models import Account, RefreshToken, VerificationToken
from apps.accounts.services import sha256_hex
from apps.accounts.constants import AccountStatus
from apps.core.models import Notification

pytestmark = pytest.mark.django_db


REGISTER_PAYLOAD = {
    "email": "new@example.com",
    "display_name": "New User",
    "password1": "Passw0rd!123",
    "password2": "Passw0rd!123",
}


def test_registration_creates_pending_account(api_client):
    response = api_client.post(
        "/api/auth/registration/", REGISTER_PAYLOAD, format="json"
    )

    assert response.status_code == 201, response.data
    account = Account.objects.get(email="new@example.com")
    assert account.status == AccountStatus.PENDING_VERIFICATION
    assert account.email_verified is False
    assert account.display_name == "New User"
    assert len(mail.outbox) == 1
    assert VerificationToken.objects.filter(account=account).count() == 1
    assert Notification.objects.filter(
        account=account, type=Notification.Type.VERIFICATION_EMAIL
    ).exists()

    # No tokens are issued while email verification is mandatory.
    assert "access" not in response.data


def test_login_is_blocked_until_email_is_verified(api_client):
    api_client.post("/api/auth/registration/", REGISTER_PAYLOAD, format="json")

    response = api_client.post(
        "/api/auth/login/",
        {"email": "new@example.com", "password": "Passw0rd!123"},
        format="json",
    )
    assert response.status_code == 400
    assert "verified" in str(response.data).lower()


def test_email_confirmation_activates_account(api_client):
    api_client.post("/api/auth/registration/", REGISTER_PAYLOAD, format="json")

    body = mail.outbox[0].body
    match = re.search(r"account-confirm-email/([^/\s]+)/", body)
    assert match, body
    key = match.group(1)

    response = api_client.post(
        "/api/auth/registration/verify-email/", {"key": key}, format="json"
    )
    assert response.status_code == 200, response.data

    account = Account.objects.get(email="new@example.com")
    assert account.status == AccountStatus.ACTIVE
    assert account.email_verified is True
    assert not VerificationToken.objects.filter(
        account=account, consumed_at__isnull=True
    ).exists()


def test_login_returns_jwt_and_mirrors_refresh_token(api_client, user):
    response = api_client.post(
        "/api/auth/login/",
        {"email": user.email, "password": "Passw0rd!123"},
        format="json",
    )

    assert response.status_code == 200, response.data
    assert response.data["access"]
    assert response.data["refresh"]
    assert response.data["user"]["email"] == user.email

    record = RefreshToken.objects.get(account=user)
    assert record.revoked is False
    assert record.token_hash == sha256_hex(response.data["refresh"])
    assert record.token_hash != response.data["refresh"]

    user.refresh_from_db()
    assert user.failed_attempts == 0
    assert user.last_login_at is not None


def test_login_ignores_a_leftover_session_cookie(user):
    """A Django session cookie must not trigger DRF's CSRF check on login."""
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(user)

    response = client.post(
        "/api/auth/login/",
        {"email": user.email, "password": "Passw0rd!123"},
        format="json",
    )

    assert response.status_code == 200, response.data
    assert response.data["access"]


def test_failed_logins_lock_the_account(api_client, user, settings):
    settings.MAX_FAILED_LOGIN_ATTEMPTS = 3
    settings.LOGIN_LOCKOUT_MINUTES = 15

    for _ in range(3):
        response = api_client.post(
            "/api/auth/login/",
            {"email": user.email, "password": "wrong-password"},
            format="json",
        )
        assert response.status_code == 400

    user.refresh_from_db()
    assert user.failed_attempts == 3
    assert user.status == AccountStatus.LOCKED
    assert user.locked_until > timezone.now()

    response = api_client.post(
        "/api/auth/login/",
        {"email": user.email, "password": "Passw0rd!123"},
        format="json",
    )
    assert response.status_code == 400
    assert "locked" in str(response.data).lower()


def test_expired_lock_allows_login_and_resets_counter(api_client, user, settings):
    settings.MAX_FAILED_LOGIN_ATTEMPTS = 3
    user.status = AccountStatus.LOCKED
    user.failed_attempts = 3
    user.locked_until = timezone.now() - timezone.timedelta(minutes=1)
    user.save(update_fields=["status", "failed_attempts", "locked_until"])

    response = api_client.post(
        "/api/auth/login/",
        {"email": user.email, "password": "Passw0rd!123"},
        format="json",
    )
    assert response.status_code == 200, response.data

    user.refresh_from_db()
    assert user.status == AccountStatus.ACTIVE
    assert user.failed_attempts == 0
    assert user.locked_until is None


def test_refresh_rotates_and_mirrors_tokens(api_client, user):
    login = api_client.post(
        "/api/auth/login/",
        {"email": user.email, "password": "Passw0rd!123"},
        format="json",
    )
    old_refresh = login.data["refresh"]

    response = api_client.post(
        "/api/auth/token/refresh/", {"refresh": old_refresh}, format="json"
    )
    assert response.status_code == 200, response.data
    new_refresh = response.data["refresh"]
    assert new_refresh and new_refresh != old_refresh

    old_record = RefreshToken.objects.get(token_hash=sha256_hex(old_refresh))
    new_record = RefreshToken.objects.get(token_hash=sha256_hex(new_refresh))
    assert old_record.revoked is True
    assert new_record.revoked is False
    assert RefreshToken.objects.filter(account=user).count() == 2


def test_logout_revokes_mirrored_refresh_token(api_client, user):
    login = api_client.post(
        "/api/auth/login/",
        {"email": user.email, "password": "Passw0rd!123"},
        format="json",
    )
    access = login.data["access"]
    refresh = login.data["refresh"]

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    response = api_client.post("/api/auth/logout/", {"refresh": refresh}, format="json")
    assert response.status_code == 200, response.data

    record = RefreshToken.objects.get(token_hash=sha256_hex(refresh))
    assert record.revoked is True


@pytest.mark.parametrize(
    "payload",
    [
        {"access_token": "fake-token"},
        {"id_token": "fake-token"},
        {"credential": "fake-token"},
    ],
)
def test_google_login_creates_account_and_returns_jwt(api_client, payload):
    account = Account(email="google@example.com", display_name="")
    social_account = SocialAccount(
        provider="google", uid="google-uid-123", extra_data={"email": "google@example.com"}
    )
    sociallogin = SocialLogin(user=account, account=social_account)
    sociallogin.email_addresses = [
        EmailAddress(email="google@example.com", verified=True, primary=True)
    ]

    def fake_get_social_login(adapter, app, token, response=None):
        sociallogin.provider = adapter.get_provider()
        return sociallogin

    with patch.object(
        SocialLoginSerializer, "get_social_login", side_effect=fake_get_social_login
    ):
        response = api_client.post("/api/auth/google/", payload, format="json")

    assert response.status_code == 200, response.data
    assert response.data["access"]
    assert response.data["refresh"]

    created = Account.objects.get(email="google@example.com")
    assert created.status == AccountStatus.ACTIVE
    assert created.email_verified is True
    assert created.display_name
    assert RefreshToken.objects.filter(account=created).exists()


def test_profile_requires_authentication(api_client):
    assert api_client.get("/api/auth/user/").status_code == 401


def test_health_endpoint_is_public(api_client):
    response = api_client.get("/api/health/")
    assert response.status_code == 200
    assert response.data["database"] == "ok"


@override_settings(ACCOUNT_EMAIL_VERIFICATION="none")
def test_registration_auto_activates_when_verification_is_disabled(api_client):
    response = api_client.post(
        "/api/auth/registration/", REGISTER_PAYLOAD, format="json"
    )

    assert response.status_code == 201, response.data
    account = Account.objects.get(email="new@example.com")
    assert account.status == AccountStatus.ACTIVE
    assert account.email_verified is True
    assert response.data.get("access")

    login = api_client.post(
        "/api/auth/login/",
        {"email": "new@example.com", "password": "Passw0rd!123"},
        format="json",
    )
    assert login.status_code == 200, login.data
    assert login.data["access"]


def test_profile_can_update_display_name_but_not_email(api_client, user):
    api_client.force_authenticate(user=user)

    response = api_client.patch(
        "/api/auth/user/",
        {"display_name": "Updated Name", "email": "hacker@example.com"},
        format="json",
    )

    assert response.status_code == 200, response.data
    user.refresh_from_db()
    assert user.display_name == "Updated Name"
    assert user.email == "user@example.com"


def test_profile_rejects_blank_display_name(api_client, user):
    api_client.force_authenticate(user=user)

    response = api_client.patch(
        "/api/auth/user/", {"display_name": "   "}, format="json"
    )

    assert response.status_code == 400
    user.refresh_from_db()
    assert user.display_name == "Test User"
