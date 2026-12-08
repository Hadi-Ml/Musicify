"""Bridge allauth's email-confirmation lifecycle into our own tables."""

from datetime import timedelta

from allauth.account.signals import email_confirmation_sent, email_confirmed
from django.conf import settings
from django.dispatch import receiver
from django.utils import timezone

from apps.core.models import Notification

from .constants import AccountStatus
from .services import consume_verification_tokens, record_verification_token


@receiver(email_confirmation_sent)
def mirror_verification_token(sender, request, confirmation, signup, **kwargs):
    account = confirmation.email_address.user
    expires_at = timezone.now() + timedelta(
        days=settings.ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS
    )
    token = record_verification_token(
        account=account, key=confirmation.key, expires_at=expires_at
    )
    Notification.objects.create(
        account=account,
        type=Notification.Type.VERIFICATION_EMAIL,
        payload={
            "email": confirmation.email_address.email,
            "verification_token_id": str(token.id),
        },
    )


@receiver(email_confirmed)
def activate_verified_account(sender, request, email_address, **kwargs):
    account = email_address.user
    update_fields = []
    if not account.email_verified:
        account.email_verified = True
        update_fields.append("email_verified")
    if account.status == AccountStatus.PENDING_VERIFICATION:
        account.status = AccountStatus.ACTIVE
        update_fields.append("status")
    if update_fields:
        account.save(update_fields=update_fields)
    consume_verification_tokens(account=account)
