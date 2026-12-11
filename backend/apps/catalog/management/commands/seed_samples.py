"""Seed the shared catalogue from the local ``samples/`` directory.

Only files that actually exist are imported: the copyrighted reference MP3s
are git-ignored, while the generated demo track is committed. Importing uses
the same content-addressed pipeline as a user upload, so running the command
twice never duplicates a track or an audio blob.
"""

from __future__ import annotations

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import Account
from apps.catalog.models import Track
from apps.catalog.services import (
    add_to_library,
    get_system_account,
    import_uploaded_file,
)
from apps.lyrics.models import Lyrics
from apps.lyrics.services import create_lyrics_version, resolve_and_store

# (relative path, title, artist, album, genre)
SAMPLES = (
    (
        "1_1 - WONDERLAND - Neoni (320).mp3",
        "WONDERLAND",
        "Neoni",
        "Wars In A Wonderland",
        "Electronic",
    ),
    (
        "1_1 - Kingdom Of Cards - Bad Omens (320).mp3",
        "Kingdom Of Cards",
        "Bad Omens",
        "Finding God Before God Finds Me (Deluxe)",
        "Metal",
    ),
    (
        "1_8 - Said  Done - Bad Omens (320).mp3",
        "Said & Done",
        "Bad Omens",
        "Finding God Before God Finds Me (Deluxe)",
        "Metal",
    ),
)

DEMO = (
    "demo/word-sync.mp3",
    "Word Sync Demo",
    "Musicify Demo",
    "License-clean generated demo",
    "Demo",
)
DEMO_LRC = "demo/word-sync.lrc"


class Command(BaseCommand):
    help = "Import available local samples into the shared catalogue."

    def add_arguments(self, parser):
        parser.add_argument(
            "--samples-root",
            default=str(Path(settings.BASE_DIR).parent / "samples"),
            help="Directory holding the sample MP3s (default: <repo>/samples).",
        )
        parser.add_argument(
            "--account",
            default="",
            help="Optional email of a user whose library should receive the tracks.",
        )
        parser.add_argument(
            "--with-lyrics",
            action="store_true",
            help="Fetch provider lyrics for every imported track.",
        )
        parser.add_argument(
            "--refresh-lyrics",
            action="store_true",
            help="Re-resolve lyrics even when a canonical version already exists.",
        )
        parser.add_argument(
            "--public",
            action="store_true",
            help="Publish imported tracks in the shared catalogue (default).",
        )
        parser.add_argument(
            "--unlisted",
            action="store_true",
            help="Keep imported tracks unlisted (visible to library owners only).",
        )

    def handle(self, *args, **options):
        root = Path(options["samples_root"])
        if not root.is_dir():
            raise CommandError(f"Samples directory not found: {root}")

        library_account = None
        if options["account"]:
            library_account = Account.objects.filter(
                email__iexact=options["account"]
            ).first()
            if library_account is None:
                raise CommandError(f"No account with email {options['account']!r}.")

        visibility = (
            Track.Visibility.UNLISTED
            if options["unlisted"]
            else Track.Visibility.PUBLIC
        )

        system = get_system_account()
        imported = 0
        missing = 0

        for relative, title, artist, album, genre in (*SAMPLES, DEMO):
            path = root / relative
            if not path.is_file():
                missing += 1
                continue
            track, audio, membership = import_uploaded_file(
                account=system,
                source=path,
                original_name=path.name,
                title=title,
                artist=artist,
                album=album,
                genre=genre,
                visibility=visibility,
                move=False,
            )
            imported += 1
            self.stdout.write(
                f"  {title} -> {track.id} ({audio.blob.format}, "
                f"{audio.blob.size_bytes} bytes)"
            )
            if library_account is not None:
                add_to_library(library_account, track)
                self.stdout.write(
                    f"    added to {library_account.email}'s library ({membership.id})"
                )

        demo_path = root / DEMO_LRC
        if demo_path.is_file():
            demo_track = Track.objects.filter(title=DEMO[1]).first()
            if demo_track is not None:
                text = demo_path.read_text(encoding="utf-8-sig")
                if not demo_track.lyrics_versions.filter(is_active=True).exists():
                    create_lyrics_version(
                        track=demo_track,
                        lrc_text=text,
                        source=Lyrics.Source.MANUAL,
                        provider_name="sample",
                    )
                    self.stdout.write("  attached the committed demo LRC")

        if options["with_lyrics"]:
            for track in Track.objects.filter(source_type=Track.SourceType.UPLOADED_FILE):
                if (
                    not options["refresh_lyrics"]
                    and track.lyrics_versions.filter(is_active=True).exists()
                ):
                    continue
                result = resolve_and_store(track, force=options["refresh_lyrics"])
                provider = result.candidate.provider if result.candidate else "none"
                self.stdout.write(
                    f"  lyrics {track.title}: "
                    f"{'stored' if result.created else ('found' if result.lyrics else 'missing')}"
                    f" ({provider})"
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"Imported {imported} sample(s); {missing} not present locally."
            )
        )
