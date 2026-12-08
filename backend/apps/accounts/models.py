import uuid

from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.db import models
from django.utils import timezone

from .constants import AccountRole, AccountStatus, AdminLevel
from .managers import AccountManager, AdminManager, RegisteredUserManager


class Account(AbstractBaseUser, PermissionsMixin):
    """Single concrete user table with a role discriminator.

    ``RegisteredUser`` and ``Admin`` are proxy models over this table; the
    subtype-specific columns below are nullable and only populated for the
    matching role.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    display_name = models.CharField(max_length=150)
    role = models.CharField(
        max_length=20,
        choices=AccountRole.choices,
        default=AccountRole.REGISTERED_USER,
        db_index=True,
    )
    status = models.CharField(
        max_length=24,
        choices=AccountStatus.choices,
        default=AccountStatus.PENDING_VERIFICATION,
        db_index=True,
    )
    failed_attempts = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    email_verified = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # --- RegisteredUser-only fields -------------------------------------
    upload_quota_mb = models.PositiveIntegerField(null=True, blank=True)
    last_login_at = models.DateTimeField(null=True, blank=True)

    # --- Admin-only fields ----------------------------------------------
    admin_level = models.CharField(
        max_length=20, choices=AdminLevel.choices, null=True, blank=True
    )
    department = models.CharField(max_length=160, blank=True, default="")

    objects = AccountManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["display_name"]

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "account"
        verbose_name_plural = "accounts"

    def __str__(self) -> str:
        return self.display_name or self.email

    def get_username(self) -> str:
        """Email doubles as the username for allauth/admin display purposes."""
        return self.email

    def get_full_name(self) -> str:
        return self.display_name

    def get_short_name(self) -> str:
        return self.display_name.split(" ")[0] if self.display_name else self.email

    @property
    def is_active(self) -> bool:
        """Django/allauth compatibility.

        Pending and temporarily locked accounts are allowed to reach our login
        serializer, which produces a precise error. Removed accounts never
        authenticate.
        """
        return self.status != AccountStatus.REMOVED

    @property
    def is_locked(self) -> bool:
        if self.status != AccountStatus.LOCKED:
            return False
        if self.locked_until is None:
            return True
        return timezone.now() < self.locked_until

    @property
    def is_registered_user(self) -> bool:
        return self.role == AccountRole.REGISTERED_USER

    @property
    def is_admin(self) -> bool:
        return self.role == AccountRole.ADMIN

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        super().save(*args, **kwargs)


class RegisteredUser(Account):
    objects = RegisteredUserManager()

    class Meta:
        proxy = True
        verbose_name = "registered user"
        verbose_name_plural = "registered users"


class Admin(Account):
    objects = AdminManager()

    class Meta:
        proxy = True
        verbose_name = "admin"
        verbose_name_plural = "admins"


class RefreshToken(models.Model):
    """Application-level session record mirroring SimpleJWT refresh tokens.

    SimpleJWT remains the authority for signing/rotating tokens; this table
    keeps a hashed audit trail (device info, expiry, revocation) for the
    account's active sessions.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(
        Account, on_delete=models.CASCADE, related_name="refresh_tokens"
    )
    token_hash = models.CharField(max_length=64, unique=True)
    issued_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    revoked = models.BooleanField(default=False)
    device_info = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-issued_at"]
        indexes = [
            models.Index(fields=["account", "revoked"], name="refreshtoken_acct_rev_idx"),
        ]

    def __str__(self) -> str:
        return f"refresh token {self.id} ({'revoked' if self.revoked else 'active'})"


class VerificationToken(models.Model):
    """Hashed mirror of allauth email-confirmation keys."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(
        Account, on_delete=models.CASCADE, related_name="verification_tokens"
    )
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-expires_at"]
        indexes = [
            models.Index(
                fields=["account", "consumed_at"], name="veriftoken_acct_consumed_idx"
            ),
        ]

    def __str__(self) -> str:
        return f"verification token {self.id}"
