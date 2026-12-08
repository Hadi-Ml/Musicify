from django.db import models


class AccountRole(models.TextChoices):
    REGISTERED_USER = "registered_user", "Registered user"
    ADMIN = "admin", "Admin"


class AccountStatus(models.TextChoices):
    PENDING_VERIFICATION = "pending_verification", "Pending verification"
    ACTIVE = "active", "Active"
    LOCKED = "locked", "Locked"
    REMOVED = "removed", "Removed"


class AdminLevel(models.TextChoices):
    MODERATOR = "moderator", "Moderator"
    SUPER_ADMIN = "super_admin", "Super admin"
