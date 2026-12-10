from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Track
from .services import revoke_share_links_for_song


@receiver(post_save, sender=Track)
def revoke_links_when_song_removed(sender, instance, **kwargs):
    """Constraint #5 safety net: removal always revokes active share links."""
    if instance.moderation_status == Track.ModerationStatus.REMOVED:
        revoke_share_links_for_song(instance)
