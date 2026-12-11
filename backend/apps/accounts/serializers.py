from allauth.account.adapter import get_adapter
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from dj_rest_auth.registration.serializers import RegisterSerializer as BaseRegisterSerializer
from dj_rest_auth.registration.serializers import SocialLoginSerializer
from dj_rest_auth.serializers import LoginSerializer as BaseLoginSerializer
from rest_framework import serializers

from .constants import AccountRole, AccountStatus
from .models import Account
from .services import register_failed_attempt, reset_failed_attempts


class AccountSerializer(serializers.ModelSerializer):
    """Account profile.

    ``display_name`` is editable from the profile page; identity, role and
    verification fields stay read-only.
    """

    class Meta:
        model = Account
        fields = (
            "id",
            "email",
            "display_name",
            "role",
            "status",
            "email_verified",
            "upload_quota_mb",
            "last_login_at",
            "created_at",
        )
        read_only_fields = (
            "id",
            "email",
            "role",
            "status",
            "email_verified",
            "upload_quota_mb",
            "last_login_at",
            "created_at",
        )

    def validate_display_name(self, value):
        name = value.strip()
        if not name:
            raise serializers.ValidationError("A display name is required.")
        return name


class RegisterSerializer(BaseRegisterSerializer):
    """Email/password registration with display name, no username field."""

    username = None
    display_name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    password1 = serializers.CharField(write_only=True, style={"input_type": "password"})
    password2 = serializers.CharField(write_only=True, style={"input_type": "password"})

    def get_fields(self):
        fields = super().get_fields()
        fields.pop("username", None)
        return fields

    def validate_email(self, email):
        email = get_adapter().clean_email(email)
        if Account.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError(
                _("A user is already registered with this e-mail address.")
            )
        return email

    def get_cleaned_data(self):
        return {
            "email": self.validated_data.get("email", ""),
            "password1": self.validated_data.get("password1", ""),
            "display_name": self.validated_data.get("display_name", "").strip(),
        }

    def custom_signup(self, request, user):
        from allauth.account import app_settings

        user.role = AccountRole.REGISTERED_USER
        if app_settings.EMAIL_VERIFICATION == app_settings.EmailVerificationMethod.NONE:
            # Local/dev mode: no mail catcher, so registration activates at once.
            user.status = AccountStatus.ACTIVE
            user.email_verified = True
        else:
            user.status = AccountStatus.PENDING_VERIFICATION
            user.email_verified = False
        user.save(update_fields=["role", "status", "email_verified"])


class LoginSerializer(BaseLoginSerializer):
    """Adds account status checks and the failed-attempt lockout policy."""

    @staticmethod
    def validate_email_verification_status(user, email=None):
        if not user.email_verified:
            raise serializers.ValidationError(_("E-mail is not verified."))

    def validate(self, attrs):
        email = attrs.get("email") or attrs.get("username")
        account = None
        if email:
            account = Account.objects.filter(email__iexact=email).first()

        if account is not None:
            if account.status == AccountStatus.REMOVED:
                raise serializers.ValidationError(
                    _("Unable to log in with provided credentials.")
                )
            if account.is_locked:
                raise serializers.ValidationError(
                    _("Account is temporarily locked due to failed login attempts.")
                )
            if (
                account.status == AccountStatus.PENDING_VERIFICATION
                and not account.email_verified
            ):
                raise serializers.ValidationError(_("E-mail is not verified."))

        try:
            data = super().validate(attrs)
        except serializers.ValidationError:
            if account is not None and not account.is_locked:
                register_failed_attempt(account)
            raise

        user = data["user"]
        reset_failed_attempts(user)
        user.last_login = timezone.now()
        user.last_login_at = user.last_login
        user.save(update_fields=["last_login", "last_login_at"])
        return data


class GoogleLoginSerializer(SocialLoginSerializer):
    """Accept Google Identity Services credentials (``id_token``/``credential``).

    dj-rest-auth's base serializer only accepts an access token or an
    authorization code. Google Identity Services gives the SPA an ID token,
    so we normalise it into the fields the Google adapter understands.
    """

    credential = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        if not attrs.get("access_token") and not attrs.get("code"):
            token = attrs.get("id_token") or attrs.get("credential")
            if not token:
                raise serializers.ValidationError(
                    _("An id_token, access_token or authorization code is required.")
                )
            attrs["id_token"] = token
            # The adapter decodes the ID token from ``response``; the value is
            # only used as the SocialToken payload.
            attrs["access_token"] = token
        return super().validate(attrs)
