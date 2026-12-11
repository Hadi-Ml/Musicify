"""Access rules for the shared catalogue and private libraries."""

from __future__ import annotations

from django.db.models import Q

from .models import Track


def accessible_tracks(account):
    """Tracks an account may see.

    Signed-out visitors may browse the public catalogue. Unlisted/private
    entries require a library membership or ownership.
    """
    if account is None or not getattr(account, "is_authenticated", False):
        return Track.objects.filter(visibility=Track.Visibility.PUBLIC)
    if getattr(account, "is_admin", False):
        return Track.objects.all()
    return Track.objects.filter(
        Q(visibility=Track.Visibility.PUBLIC)
        | Q(user_songs__account=account)
        | Q(created_by=account)
    ).distinct()


def can_access_track(track: Track, account) -> bool:
    if track.visibility == Track.Visibility.PUBLIC:
        return True
    if account is None or not getattr(account, "is_authenticated", False):
        return False
    if getattr(account, "is_admin", False):
        return True
    if track.created_by_id == account.pk:
        return True
    return track.user_songs.filter(account=account).exists()


def in_library(track: Track, account) -> bool:
    if account is None:
        return False
    return track.user_songs.filter(account=account).exists()


def can_manage_track(track: Track, account) -> bool:
    """Only the creator (or an admin) may change a canonical track's settings.

    Visibility belongs to the shared recording, so a library member must not be
    able to hide or publish somebody else's track.
    """
    if account is None or not getattr(account, "is_authenticated", False):
        return False
    return getattr(account, "is_admin", False) or track.created_by_id == account.pk


def can_share_track(track: Track, account) -> bool:
    """Who may create a read-only link.

    Public catalogue tracks can be shared by any signed-in listener; private and
    unlisted tracks stay with their creator (or an admin). Sharing never grants
    more than read access.
    """
    if account is None or not getattr(account, "is_authenticated", False):
        return False
    if track.visibility == Track.Visibility.PUBLIC:
        return True
    return can_manage_track(track, account)
