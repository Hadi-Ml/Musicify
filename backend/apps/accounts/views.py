"""DRF endpoints for login, logout, refresh and social sign-in."""

from allauth.socialaccount.providers.github.views import GitHubOAuth2Adapter
from allauth.socialaccount.providers.google.views import GoogleOAuth2Adapter
from allauth.socialaccount.providers.oauth2.client import OAuth2Client
from django.conf import settings
from dj_rest_auth.registration.views import RegisterView as BaseRegisterView
from dj_rest_auth.registration.views import SocialLoginView
from dj_rest_auth.views import LoginView as BaseLoginView
from dj_rest_auth.views import LogoutView as BaseLogoutView
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.views import TokenRefreshView as BaseTokenRefreshView

from .constants import AccountStatus
from .models import Account
from .serializers import GoogleLoginSerializer
from .services import (
    decode_refresh_user_id,
    record_refresh_token,
    revoke_refresh_token,
)


class RegisterView(BaseRegisterView):
    throttle_scope = "register"


class LoginView(BaseLoginView):
    throttle_scope = "login"

    def login(self):
        super().login()
        if self.refresh_token:
            record_refresh_token(
                account=self.user, token=self.refresh_token, request=self.request
            )


class LogoutView(BaseLogoutView):
    def logout(self, request):
        raw_refresh = None
        if hasattr(request, "data"):
            raw_refresh = request.data.get("refresh")
        response = super().logout(request)
        if raw_refresh:
            revoke_refresh_token(raw_refresh)
        return response


class TokenRefreshView(BaseTokenRefreshView):
    throttle_scope = "token_refresh"

    def post(self, request, *args, **kwargs):
        raw_refresh = request.data.get("refresh")
        # Decode before refreshing: rotation blacklists the old token and
        # SimpleJWT's decoder rejects blacklisted tokens.
        user_id = decode_refresh_user_id(raw_refresh) if raw_refresh else None
        response = super().post(request, *args, **kwargs)

        if response.status_code == 200 and raw_refresh:
            revoke_refresh_token(raw_refresh)
            new_refresh = response.data.get("refresh")
            if new_refresh:
                account = Account.objects.filter(pk=user_id).first() if user_id else None
                if account is not None:
                    record_refresh_token(
                        account=account, token=new_refresh, request=request
                    )
        return response


class GoogleLoginView(SocialLoginView):
    """Exchanges a Google access/ID token (from Google Identity Services) for JWTs."""

    adapter_class = GoogleOAuth2Adapter
    client_class = OAuth2Client
    callback_url = settings.GOOGLE_OAUTH_CALLBACK_URL
    serializer_class = GoogleLoginSerializer
    throttle_scope = "google"

    def login(self):
        user = self.serializer.validated_data["user"]
        if user.status == AccountStatus.REMOVED or user.is_locked:
            raise PermissionDenied("This account is not available.")
        super().login()
        if self.refresh_token:
            record_refresh_token(
                account=self.user, token=self.refresh_token, request=self.request
            )


class GitHubLoginView(SocialLoginView):
    """Exchanges a GitHub OAuth code for JWTs."""

    adapter_class = GitHubOAuth2Adapter
    client_class = OAuth2Client
    callback_url = settings.GITHUB_OAUTH_CALLBACK_URL
    throttle_scope = "github"

    def login(self):
        user = self.serializer.validated_data["user"]
        if user.status == AccountStatus.REMOVED or user.is_locked:
            raise PermissionDenied("This account is not available.")
        super().login()
        if self.refresh_token:
            record_refresh_token(
                account=self.user, token=self.refresh_token, request=self.request
            )
