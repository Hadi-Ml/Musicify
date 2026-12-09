from django.contrib.auth.base_user import BaseUserManager

from .constants import AccountRole, AccountStatus, AdminLevel


class AccountManager(BaseUserManager):
    """Manager for the concrete Account model (unfiltered by role)."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("role", AccountRole.REGISTERED_USER)
        extra_fields.setdefault("status", AccountStatus.PENDING_VERIFICATION)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("role", AccountRole.ADMIN)
        extra_fields.setdefault("status", AccountStatus.ACTIVE)
        extra_fields.setdefault("email_verified", True)
        extra_fields.setdefault("admin_level", AdminLevel.SUPER_ADMIN)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("display_name", email.split("@")[0][:150])

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superusers must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superusers must have is_superuser=True.")

        return self._create_user(email, password, **extra_fields)


class RegisteredUserManager(AccountManager):
    """Proxy manager scoped to registered users only."""

    def get_queryset(self):
        return super().get_queryset().filter(role=AccountRole.REGISTERED_USER)

    def create(self, **kwargs):
        kwargs.setdefault("role", AccountRole.REGISTERED_USER)
        return super().create(**kwargs)

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("role", AccountRole.REGISTERED_USER)
        extra_fields.setdefault("status", AccountStatus.PENDING_VERIFICATION)
        return super().create_user(email, password, **extra_fields)


class AdminManager(AccountManager):
    """Proxy manager scoped to admin accounts only."""

    def get_queryset(self):
        return super().get_queryset().filter(role=AccountRole.ADMIN)

    def create(self, **kwargs):
        kwargs.setdefault("role", AccountRole.ADMIN)
        kwargs.setdefault("status", AccountStatus.ACTIVE)
        kwargs.setdefault("email_verified", True)
        return super().create(**kwargs)

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("role", AccountRole.ADMIN)
        extra_fields.setdefault("status", AccountStatus.ACTIVE)
        extra_fields.setdefault("email_verified", True)
        extra_fields.setdefault("admin_level", AdminLevel.MODERATOR)
        extra_fields.setdefault("is_staff", True)
        return super().create_user(email, password, **extra_fields)
