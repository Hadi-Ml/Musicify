"""allauth adapters that map library flows onto our Account model."""

import json

from allauth.account.adapter import DefaultAccountAdapter
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.http import HttpResponse

from .constants import AccountRole, AccountStatus


def _fallback_display_name(data: dict) -> str:
    name = (data.get("display_name") or "").strip()
    if not name:
        name = (data.get("name") or "").strip()
    if not name:
        name = " ".join(
            part for part in (data.get("first_name"), data.get("last_name")) if part
        ).strip()
    if not name:
        name = (data.get("email") or "").split("@")[0]
    return (name or "Musicify user")[:150]


class AccountAdapter(DefaultAccountAdapter):
    """Copies the API-only ``display_name`` field onto the user before saving."""

    def save_user(self, request, user, form, commit=True):
        user = super().save_user(request, user, form, commit=False)
        data = getattr(form, "cleaned_data", {}) or {}
        user.display_name = _fallback_display_name(data)
        user.role = AccountRole.REGISTERED_USER
        if commit:
            user.save()
        return user


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    """Populates Account fields for Google sign-ups and marks them verified."""

    def populate_user(self, request, sociallogin, data):
        user = super().populate_user(request, sociallogin, data)
        user.display_name = _fallback_display_name(data)
        user.role = AccountRole.REGISTERED_USER
        return user

    def save_user(self, request, sociallogin, form=None):
        user = super().save_user(request, sociallogin, form)
        if not user.display_name:
            data = dict(getattr(sociallogin.account, "extra_data", None) or {})
            data.setdefault("email", user.email)
            user.display_name = _fallback_display_name(data)
        user.status = AccountStatus.ACTIVE
        user.email_verified = True
        user.save(update_fields=["display_name", "status", "email_verified"])
        return user

    def pre_social_login(self, request, sociallogin):
        user = sociallogin.user
        if user and user.pk:
            blocked = user.status in {
                AccountStatus.REMOVED,
                AccountStatus.LOCKED,
            }
            if blocked or user.is_locked:
                raise ImmediateHttpResponse(
                    HttpResponse(
                        json.dumps({"detail": "This account is not available."}),
                        status=403,
                        content_type="application/json",
                    )
                )
        return super().pre_social_login(request, sociallogin)
