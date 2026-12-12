"""Fill missing genres from Deezer for tracks already in the catalogue.

New uploads and imports enqueue ``enrich_track_genres`` automatically; this
command is for rows created before enrichment existed (or when the worker was
offline). It is idempotent: tracks that already have a genre are skipped unless
``--force`` is given.
"""

from __future__ import annotations

from django.core.management.base import BaseCommand

from apps.catalog.genre_lookup import lookup_track_genres
from apps.catalog.models import Track
from apps.catalog.services import assign_genres


class Command(BaseCommand):
    help = "Best-effort genre enrichment for tracks with no genre."

    def add_arguments(self, parser):
        parser.add_argument(
            "--limit",
            type=int,
            default=0,
            help="Only probe this many tracks (0 = all).",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Probe tracks that already have at least one genre.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Look up genres but do not save them.",
        )

    def handle(self, *args, **options):
        queryset = Track.objects.prefetch_related("track_artists__artist", "genres")
        if not options["force"]:
            queryset = queryset.filter(genre="", genres__isnull=True)
        queryset = queryset.distinct().order_by("created_at")
        if options["limit"]:
            queryset = queryset[: options["limit"]]

        enriched = missed = 0
        for track in queryset.iterator(chunk_size=200):
            names = lookup_track_genres(track)
            if not names:
                missed += 1
                self.stdout.write(f"  miss  {track.title}")
                continue
            enriched += 1
            self.stdout.write(f"  found {track.title}: {', '.join(names)}")
            if not options["dry_run"]:
                assign_genres(track, names)

        suffix = " (dry run)" if options["dry_run"] else ""
        self.stdout.write(
            self.style.SUCCESS(f"Enriched {enriched}, missed {missed}{suffix}.")
        )
