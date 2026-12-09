"""Service-layer helpers for accounts: lockout policy and token mirroring."""

import hashlib
from datetime import datetime, timedelta, timezone as dt_timezone

from django.conf import settings
from django.utils import timezone
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken as JWTRefreshToken

from .constants import AccountStatus
from .models import RefreshToken, VerificationToken


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _device_info(request) -> dict:
    if request is None:
        return {}
    user_agent = (request.META.get("HTTP_USER_AGENT") or "")[:255]
    return {"user_agent": user_agent}


def register_failed_attempt(account) -> None:
    """Increment the counter and lock the account once the threshold is hit."""
    account.failed_attempts += 1
    update_fields = ["failed_attempts"]

    if account.failed_attempts >= settings.MAX_FAILED_LOGIN_ATTEMPTS:
        account.status = AccountStatus.LOCKED
        account.locked_until = timezone.now() + timedelta(
            minutes=settings.LOGIN_LOCKOUT_MINUTES
        )
        update_fields += ["status", "locked_until"]

    account.save(update_fields=update_fields)


def reset_failed_attempts(account) -> None:
    """Clear the counter after a successful login, unlocking expired locks."""
    update_fields = []
    if account.failed_attempts:
        account.failed_attempts = 0
        update_fields.append("failed_attempts")
    if account.status == AccountStatus.LOCKED:
        account.status = AccountStatus.ACTIVE
        account.locked_until = None
        update_fields += ["status", "locked_until"]
    if update_fields:
        account.save(update_fields=update_fields)


def record_refresh_token(*, account, token, request=None) -> RefreshToken:
    """Persist a hashed mirror row for a SimpleJWT refresh token."""
    raw = str(token)
    decoded = JWTRefreshToken(raw)
    expires_at = datetime.fromtimestamp(decoded["exp"], tz=dt_timezone.utc)

    record, _ = RefreshToken.objects.update_or_create(
        token_hash=sha256_hex(raw),
        defaults={
            "account": account,
            "expires_at": expires_at,
            "revoked": False,
            "device_info": _device_info(request),
        },
    )
    return record


def revoke_refresh_token(raw_token: str) -> None:
    if not raw_token:
        return
    RefreshToken.objects.filter(token_hash=sha256_hex(str(raw_token))).update(
        revoked=True
    )


def revoke_all_refresh_tokens(account) -> None:
    RefreshToken.objects.filter(account=account, revoked=False).update(revoked=True)


def record_verification_token(*, account, key: str, expires_at) -> VerificationToken:
    record, _ = VerificationToken.objects.update_or_create(
        token_hash=sha256_hex(key),
        defaults={"account": account, "expires_at": expires_at, "consumed_at": None},
    )
    return record


def consume_verification_tokens(*, account) -> None:
    VerificationToken.objects.filter(account=account, consumed_at__isnull=True).update(
        consumed_at=timezone.now()
    )


def decode_refresh_user_id(raw_token: str):
    try:
        return JWTRefreshToken(raw_token)["user_id"]
    except (TokenError, KeyError):
        return None
