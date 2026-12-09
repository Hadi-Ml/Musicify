from django.db import transaction

from apps.core.models import AuditLog, Notification
from apps.moderation.models import ModerationAction

from .models import Song


@transaction.atomic
def remove_song(*, song, admin, reason, triggered_by_report=None):
    """Remove a song and cascade the moderation side-effects.

    * marks the song as removed,
    * revokes every share link,
    * writes a ModerationAction, an AuditLog and a Notification for the owner.
    """
    song = Song.objects.select_for_update().get(pk=song.pk)
    already_removed = song.moderation_status == Song.ModerationStatus.REMOVED

    if not already_removed:
        song.moderation_status = Song.ModerationStatus.REMOVED
        song.save(update_fields=["moderation_status"])

    song.share_links.filter(revoked=False).update(revoked=True)

    if already_removed:
        return song

    ModerationAction.objects.create(
        admin=admin,
        song=song,
        triggered_by_report=triggered_by_report,
        action_type=ModerationAction.ActionType.REMOVE_SONG,
        reason=reason,
    )
    AuditLog.objects.create(
        account=admin,
        action_type="song.removed",
        target_entity="Song",
        target_id=song.id,
        metadata_json={
            "reason": reason,
            "report_id": str(triggered_by_report.id) if triggered_by_report else None,
        },
    )
    Notification.objects.create(
        account=song.owner,
        type=Notification.Type.CONTENT_REMOVED,
        payload={"song_id": str(song.id), "title": song.title, "reason": reason},
    )
    return song


def revoke_share_links_for_song(song) -> int:
    """Idempotent safety net used by the post_save signal."""
    return song.share_links.filter(revoked=False).update(revoked=True)
