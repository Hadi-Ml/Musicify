from django.db import transaction
from django.db.models import Max

from apps.catalog.models import Song

from .models import Lyrics


@transaction.atomic
def create_lyrics_version(*, song, lrc_text, source, activate=True) -> Lyrics:
    """Append a new lyrics version, optionally making it the active one.

    Locks the song row so concurrent editors cannot allocate the same
    version number.
    """
    Song.objects.select_for_update().get(pk=song.pk)

    if activate:
        Lyrics.objects.filter(song=song, is_active=True).update(is_active=False)

    next_version = (
        Lyrics.objects.filter(song=song).aggregate(Max("version_number"))[
            "version_number__max"
        ]
        or 0
    ) + 1

    return Lyrics.objects.create(
        song=song,
        version_number=next_version,
        lrc_text=lrc_text,
        source=source,
        is_active=activate,
    )
