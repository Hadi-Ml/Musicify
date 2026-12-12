from __future__ import annotations

import mimetypes
import os
import re
import tempfile
from pathlib import Path

from datetime import timedelta

from django.conf import settings
from django.db.models import F, Prefetch, Q
from django.http import FileResponse, Http404, HttpResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils.http import content_disposition_header
from django.utils import timezone
from django.views import View
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.lyrics.models import Lyrics, UserLyrics

from .access import (
    accessible_tracks,
    can_access_track,
    can_manage_track,
    can_share_track,
)
from .embedding import plain_text
from .exports import (
    download_basename,
    effective_lyrics,
    export_lyrics_audio,
    render_lrc_export,
)
from .home import get_home_feed, invalidate_home_feed
from .models import Artwork, AudioBlob, ShareLink, Track, UserSong
from .serializers import (
    ShareLinkSerializer,
    TrackDetailSerializer,
    TrackSummarySerializer,
    UploadSerializer,
    VisibilityUpdateSerializer,
)
from .services import (
    QuotaExceeded,
    UploadError,
    add_to_library,
    import_uploaded_file,
    resolve_storage_path,
)

RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)$")


def _active_share(request) -> ShareLink | None:
    """Resolve a valid ``?share=`` token, if one was supplied."""
    return _resolve_share_token(request.query_params.get("share"))


def _resolve_share_token(token: str | None) -> ShareLink | None:
    if not token:
        return None
    return (
        ShareLink.objects.select_related(
            "track", "track__audio_file__blob", "track__artwork"
        )
        .filter(token=token, revoked=False)
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()))
        .first()
    )



def _detail_queryset():
    return Track.objects.select_related(
        "audio_file__blob", "artwork", "created_by"
    ).prefetch_related("track_artists__artist", "genres")


def _parse_range(header: str, size: int) -> tuple[int, int] | None:
    match = RANGE_RE.match(header.strip())
    if match is None:
        return None
    start_raw, end_raw = match.groups()
    if start_raw == "" and end_raw == "":
        return None
    if start_raw == "":
        length = int(end_raw)
        start = max(0, size - length)
        end = size - 1
    else:
        start = int(start_raw)
        end = int(end_raw) if end_raw else size - 1
    if start >= size or end < start:
        return None
    return start, min(end, size - 1)


class SongPagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 200


class HomeFeedView(APIView):
    """Public, Redis-backed discovery payload for the home page."""

    permission_classes = [AllowAny]

    def get(self, request):
        response = Response(get_home_feed())
        # The payload is global and contains no private state. Let the browser
        # keep it briefly while Redis absorbs the cross-user load.
        response["Cache-Control"] = "public, max-age=60, stale-while-revalidate=300"
        return response


class SongListCreateView(APIView):
    throttle_scope = "upload"

    def get_permissions(self):
        # Browsing the public catalogue is open to signed-out visitors; every
        # mutation (upload) still requires a session.
        if self.request.method == "GET":
            return [AllowAny()]
        return [IsAuthenticated()]

    def get_throttles(self):
        if self.request.method == "POST":
            return [ScopedRateThrottle()]
        return []

    def get(self, request):
        queryset = accessible_tracks(request.user)
        scope = request.query_params.get("scope", "all")
        if not request.user.is_authenticated:
            # Guests may only browse what is public.
            scope = "catalogue"
        if scope == "library":
            queryset = queryset.filter(user_songs__account=request.user)
        elif scope == "catalogue":
            queryset = queryset.filter(visibility=Track.Visibility.PUBLIC)
        genre = request.query_params.get("genre", "").strip()
        if genre:
            queryset = queryset.filter(
                Q(genre__iexact=genre) | Q(genres__name__iexact=genre)
            ).distinct()
        search = request.query_params.get("q", "").strip()
        if search:
            queryset = queryset.filter(
                Q(title__icontains=search)
                | Q(album__icontains=search)
                | Q(genre__icontains=search)
                | Q(genres__name__icontains=search)
                | Q(track_artists__artist__name__icontains=search)
            ).distinct()

        queryset = queryset.select_related(
            "audio_file__blob", "artwork", "created_by"
        ).prefetch_related(
            "track_artists__artist",
            "genres",
            Prefetch(
                "lyrics_versions",
                queryset=Lyrics.objects.filter(is_active=True),
                to_attr="active_lyrics",
            ),
            Prefetch(
                "user_lyrics",
                queryset=(
                    UserLyrics.objects.filter(account=request.user)
                    if request.user.is_authenticated
                    else UserLyrics.objects.none()
                ),
                to_attr="my_lyrics",
            ),
        )
        paginator = SongPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = TrackSummarySerializer(
            page, many=True, context={"request": request}
        )
        return paginator.get_paginated_response(serializer.data)

    def post(self, request):
        upload = request.FILES.get("file")
        if upload is None:
            return Response(
                {"code": "missing_file", "detail": "A file is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = UploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        upload_dir = Path(settings.MEDIA_ROOT) / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        suffix = Path(upload.name or "audio.mp3").suffix.lower()
        descriptor, temp_name = tempfile.mkstemp(
            dir=upload_dir, prefix=".upload-", suffix=suffix
        )
        temp_path = Path(temp_name)
        try:
            with os.fdopen(descriptor, "wb") as handle:
                for chunk in upload.chunks():
                    handle.write(chunk)
            track, _, _ = import_uploaded_file(
                account=request.user,
                source=temp_path,
                original_name=upload.name or "",
                title=data.get("title", ""),
                artist=data.get("artist", ""),
                album=data.get("album", ""),
                genre=data.get("genre", ""),
                visibility=data.get("visibility", Track.Visibility.UNLISTED),
                move=True,
            )
        except UploadError as exc:
            temp_path.unlink(missing_ok=True)
            return Response(
                {"code": exc.code, "detail": exc.message},
                status=exc.status_code,
            )
        except QuotaExceeded as exc:
            temp_path.unlink(missing_ok=True)
            return Response(
                {"code": exc.code, "detail": exc.message},
                status=exc.status_code,
            )
        finally:
            temp_path.unlink(missing_ok=True)

        # A first upload should get lyrics without waiting for a client refresh.
        try:
            from apps.lyrics.tasks import collect_lyrics

            collect_lyrics.delay(str(track.id))
        except Exception:  # noqa: BLE001 - broker is optional in dev
            try:
                collect_lyrics(str(track.id))
            except Exception:  # noqa: BLE001 - provider outage must not break upload
                pass

        track = _detail_queryset().get(pk=track.pk)
        return Response(
            TrackDetailSerializer(track, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class SongDetailView(APIView):
    def get_permissions(self):
        if self.request.method == "GET":
            return [AllowAny()]
        return [IsAuthenticated()]

    def get(self, request, pk):
        track = get_object_or_404(_detail_queryset(), pk=pk)
        if not can_access_track(track, request.user):
            raise Http404
        return Response(
            TrackDetailSerializer(track, context={"request": request}).data
        )

    def post(self, request, pk):
        """Add a visible catalogue track to the caller's library."""
        track = get_object_or_404(Track, pk=pk)
        if not can_access_track(track, request.user):
            raise Http404
        add_to_library(request.user, track, source=UserSong.Source.SAVED)
        track = _detail_queryset().get(pk=track.pk)
        return Response(
            TrackDetailSerializer(track, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )

    def delete(self, request, pk):
        """Remove the track from *this* user's library.

        The canonical ``Track``, its ``AudioBlob`` and canonical lyrics are
        shared with other accounts and are never deleted here.
        """
        track = get_object_or_404(Track, pk=pk)
        if not can_access_track(track, request.user):
            raise Http404
        UserSong.objects.filter(account=request.user, track=track).delete()
        invalidate_home_feed()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def patch(self, request, pk):
        """Change the shared recording's visibility (creator/admin only)."""
        track = get_object_or_404(Track, pk=pk)
        if not can_access_track(track, request.user):
            raise Http404
        if not can_manage_track(track, request.user):
            return Response(
                {"code": "not_owner", "detail": "Only the uploader can change visibility."},
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = VisibilityUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        track.visibility = serializer.validated_data["visibility"]
        track.save(update_fields=["visibility"])
        invalidate_home_feed()
        track = _detail_queryset().get(pk=track.pk)
        return Response(
            TrackDetailSerializer(track, context={"request": request}).data
        )


class TrackShareView(APIView):
    """Create, inspect and revoke a read-only share link for one track."""

    permission_classes = [IsAuthenticated]

    def _track(self, request, pk) -> Track:
        track = get_object_or_404(_detail_queryset(), pk=pk)
        if not can_access_track(track, request.user):
            raise Http404
        if not can_share_track(track, request.user):
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("Only the uploader or an admin can share this track.")
        return track

    def _existing(self, track, account):
        return (
            ShareLink.objects.filter(track=track, created_by=account, revoked=False)
            .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()))
            .first()
        )

    def get(self, request, pk):
        track = self._track(request, pk)
        link = self._existing(track, request.user)
        return Response({"share": ShareLinkSerializer(link).data if link else None})

    def post(self, request, pk):
        track = self._track(request, pk)
        link = self._existing(track, request.user)
        created = link is None
        if link is None:
            days = int(getattr(settings, "SHARE_LINK_TTL_DAYS", 30))
            link = ShareLink.objects.create(
                track=track,
                created_by=request.user,
                expires_at=timezone.now() + timedelta(days=days) if days > 0 else None,
            )
        return Response(
            {"share": ShareLinkSerializer(link).data},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def delete(self, request, pk):
        track = self._track(request, pk)
        revoked = ShareLink.objects.filter(
            track=track, created_by=request.user, revoked=False
        ).update(revoked=True)
        return Response({"revoked": revoked})


class SharedTrackView(APIView):
    """Public, read-only track payload for a valid share token."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, token):
        link = _resolve_share_token(token)
        if link is None:
            raise Http404
        ShareLink.objects.filter(pk=link.pk).update(access_count=F("access_count") + 1)
        track = _detail_queryset().get(pk=link.track_id)
        data = TrackDetailSerializer(
            track,
            context={"request": request, "share_token": link.token},
        ).data
        data["share"] = {
            "token": link.token,
            "expiresAt": link.expires_at.isoformat() if link.expires_at else None,
        }
        return Response(data)


def _share_poster_path(token: str) -> Path:
    return Path(settings.MEDIA_ROOT) / "share-posters" / f"{token}.png"


def _share_poster_urls(track: Track, link: ShareLink) -> tuple[str | None, str | None]:
    """Return (generated poster, cover art) relative URLs for link previews."""
    custom = f"/api/share/{link.token}/poster.png"
    if not _share_poster_path(link.token).is_file():
        custom = None
    artwork = None
    if track.artwork_id:
        artwork = f"/api/artwork/{track.artwork.sha256}/?share={link.token}"
    return custom, artwork


class ShareCardView(View):
    """Server-rendered link preview for ``/share/<token>``.

    Messaging apps do not execute the Vue app, so the link preview must carry the
    Open Graph tags in the first HTML response. Humans are sent straight on to
    the interactive ``/listen/<token>`` page.
    """

    def get(self, request, token):
        link = _resolve_share_token(token)
        if link is None:
            return render(
                request,
                "catalog/share_card.html",
                {"expired": True, "site_name": "Musicify"},
                status=404,
            )

        track = _detail_queryset().get(pk=link.track_id)
        artist = ", ".join(
            track_artist.artist.name for track_artist in track.track_artists.all()
        )
        artist = artist or "Unknown artist"

        lyrics, _source = effective_lyrics(track)
        lyric_line = ""
        if lyrics is not None:
            lyric_line = next(
                (
                    line.strip()
                    for line in plain_text(lyrics.lrc_text).splitlines()
                    if line.strip()
                ),
                "",
            )

        custom_poster, artwork = _share_poster_urls(track, link)
        poster = custom_poster or artwork
        audio = getattr(track, "audio_file", None)
        audio_url = (
            f"/api/audio/{audio.blob.sha256}/?share={link.token}" if audio else None
        )

        context = {
            "expired": False,
            "site_name": "Musicify",
            "title": track.title,
            "artist": artist,
            "album": track.album,
            "lyric_line": lyric_line,
            "description": (
                f"“{lyric_line}” — Listen to {track.title} with synced lyrics on Musicify."
                if lyric_line
                else f"Listen to {artist} — {track.title} with synced lyrics on Musicify."
            ),
            "canonical_url": request.build_absolute_uri(f"/share/{link.token}"),
            "listen_url": request.build_absolute_uri(f"/listen/{link.token}"),
            "poster_url": request.build_absolute_uri(poster) if poster else None,
            "audio_url": (
                request.build_absolute_uri(audio_url) if audio_url else None
            ),
            "duration_seconds": track.duration_sec,
        }
        return render(request, "catalog/share_card.html", context)


class SharePosterFileView(APIView):
    """Read/serve the generated share poster for a token.

    The browser draws the Spotify-style poster on a canvas (cover, title, lyric
    line) and uploads it here so the public link preview shows exactly the same
    image. A missing poster simply falls back to the cover art in the OG tags.
    """

    permission_classes = [AllowAny]

    def get(self, request, token):
        link = _resolve_share_token(token)
        if link is None:
            raise Http404
        path = _share_poster_path(link.token)
        if not path.is_file():
            raise Http404
        response = FileResponse(path.open("rb"), content_type="image/png")
        response["Cache-Control"] = "public, max-age=300"
        response["ETag"] = f'"{link.token}"'
        return response

    def post(self, request, token):
        if not request.user.is_authenticated:
            return Response({"detail": "Authentication required."}, status=401)
        link = _resolve_share_token(token)
        if link is None:
            raise Http404
        if not (request.user.is_admin or link.created_by_id == request.user.pk):
            return Response({"detail": "Not your share link."}, status=403)

        upload = request.FILES.get("poster")
        if upload is None:
            return Response({"code": "missing_poster"}, status=400)
        if upload.size > 10 * 1024 * 1024:
            return Response({"code": "poster_too_large"}, status=413)
        if upload.content_type != "image/png":
            return Response({"code": "invalid_poster"}, status=400)

        target = _share_poster_path(link.token)
        target.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temp_name = tempfile.mkstemp(
            dir=target.parent, prefix=f".{link.token}-", suffix=".png"
        )
        os.close(descriptor)
        temp_path = Path(temp_name)
        try:
            with temp_path.open("wb") as handle:
                for chunk in upload.chunks():
                    handle.write(chunk)
            os.replace(temp_path, target)
        finally:
            temp_path.unlink(missing_ok=True)

        return Response({"poster": f"/api/share/{link.token}/poster.png"})


class AudioStreamView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, sha256):
        blob = get_object_or_404(AudioBlob, sha256=sha256)
        share = _active_share(request)
        shared_audio = getattr(share.track, "audio_file", None) if share else None
        allowed = bool(shared_audio and shared_audio.blob.sha256 == sha256)
        if not allowed:
            # Public catalogue audio can be streamed by signed-out listeners.
            allowed = blob.audio_files.filter(
                track__visibility=Track.Visibility.PUBLIC
            ).exists()
        if not allowed and request.user.is_authenticated:
            allowed = (
                request.user.is_admin
                or blob.audio_files.filter(
                    track__user_songs__account=request.user
                ).exists()
                or blob.audio_files.filter(track__created_by=request.user).exists()
            )
        if not allowed:
            raise Http404
        path = resolve_storage_path(blob.storage_path)
        if not path.is_file():
            raise Http404

        size = path.stat().st_size
        etag = f'"{blob.sha256}"'
        if request.headers.get("If-None-Match") == etag:
            response = HttpResponse(status=304)
            response["ETag"] = etag
            return response

        range_header = request.headers.get("Range", "")
        parsed = _parse_range(range_header, size) if range_header else None
        if range_header and parsed is None and not range_header.startswith("bytes=0-"):
            response = HttpResponse(status=416)
            response["Content-Range"] = f"bytes */{size}"
            return response

        content_type = mimetypes.guess_type(path.name)[0] or "audio/mpeg"
        if parsed is None:
            start, end = 0, size - 1
            status_code = 200
        else:
            start, end = parsed
            status_code = 206
        length = end - start + 1

        def stream():
            with path.open("rb") as handle:
                handle.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = handle.read(min(64 * 1024, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    yield chunk

        response = StreamingHttpResponse(
            stream(), status=status_code, content_type=content_type
        )
        response["Content-Length"] = str(length)
        response["Accept-Ranges"] = "bytes"
        if status_code == 206:
            response["Content-Range"] = f"bytes {start}-{end}/{size}"
        response["ETag"] = etag
        response["Cache-Control"] = "private, max-age=31536000, immutable"
        return response


class ArtworkView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, sha256):
        artwork = get_object_or_404(Artwork, sha256=sha256)
        share = _active_share(request)
        allowed = bool(share and share.track.artwork_id and share.track.artwork.sha256 == sha256)
        if not allowed:
            # Cover art for a public track is part of the public catalogue.
            allowed = artwork.tracks.filter(visibility=Track.Visibility.PUBLIC).exists()
        if not allowed and request.user.is_authenticated:
            allowed = (
                request.user.is_admin
                or artwork.tracks.filter(
                    Q(visibility=Track.Visibility.PUBLIC)
                    | Q(user_songs__account=request.user)
                    | Q(created_by=request.user)
                ).exists()
            )
        if not allowed:
            raise Http404
        path = resolve_storage_path(artwork.storage_path)
        if not path.is_file():
            raise Http404
        response = FileResponse(path.open("rb"), content_type=artwork.mime)
        response["Cache-Control"] = "private, max-age=31536000, immutable"
        response["ETag"] = f'"{artwork.sha256}"'
        return response


class DownloadView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        track = get_object_or_404(_detail_queryset(), pk=pk)
        share = _active_share(request)
        shared = bool(share and share.track_id == track.pk)
        if not shared and not (
            request.user.is_authenticated and can_access_track(track, request.user)
        ):
            raise Http404

        # ``mine`` only applies to a signed-in owner downloading their own
        # lyric overlay; a public share link always serves canonical lyrics.
        version = request.query_params.get("lyrics", "canonical")
        account = request.user if request.user.is_authenticated else None
        mine = version == "mine" and not shared
        basename = download_basename(track)
        export_format = (request.query_params.get("kind") or "mp3").lower()

        if export_format == "lrc":
            lyrics, _ = effective_lyrics(track, account if mine else None)
            if lyrics is None:
                return Response(
                    {"code": "no_lyrics", "detail": "No lyrics are available for this track."},
                    status=status.HTTP_409_CONFLICT,
                )
            # The exact text the embedder writes, so the LRC and MP3 pair up.
            content = render_lrc_export(track, lyrics.lrc_text)
            response = HttpResponse(content, content_type="text/plain; charset=utf-8")
            response["Content-Disposition"] = content_disposition_header(
                True, f"{basename}.lrc"
            )
            # A new overlay must be visible immediately; the export URL does
            # not change when the user edits lyrics, so browsers must revalidate.
            response["Cache-Control"] = "private, no-cache"
            return response

        if export_format != "mp3":
            return Response(
                {"code": "invalid_format", "detail": "Download format must be mp3 or lrc."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            path = export_lyrics_audio(
                track,
                account=account,
                version="mine" if mine else "canonical",
            )
        except Exception as exc:  # noqa: BLE001 - EmbedError and IO errors
            code = getattr(exc, "code", "export_failed")
            message = getattr(exc, "message", str(exc))
            return Response(
                {"code": code, "detail": message},
                status=status.HTTP_409_CONFLICT,
            )
        response = FileResponse(
            path.open("rb"),
            as_attachment=True,
            filename=f"{basename}.mp3",
            content_type="audio/mpeg",
        )
        # Same reasoning as the LRC branch: edits are not part of the URL.
        response["Cache-Control"] = "private, no-cache"
        return response
