from __future__ import annotations

from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.access import can_access_track
from apps.catalog.models import Track
from apps.catalog.serializers import LyricsWriteSerializer

from .lrc import MAX_LRC_BYTES
from .models import Lyrics, UserLyrics
from .services import (
    delete_user_lyrics,
    get_active_lyrics,
    get_effective_lyrics,
    lyrics_etag,
    save_user_lyrics,
    serialize_lyrics,
)


def _track(pk) -> Track:
    return get_object_or_404(Track, pk=pk)


def _check_access(track, request):
    if not can_access_track(track, request.user):
        raise Http404


def _payload(track, account) -> tuple[dict | None, str, str | None]:
    lyrics, source = get_effective_lyrics(track, account)
    if lyrics is None:
        return None, "missing", None
    return serialize_lyrics(lyrics, source=source), source, lyrics_etag(lyrics)


class LyricsView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "lyrics_write"

    def get_throttles(self):
        if self.request.method in {"PUT", "PATCH", "DELETE"}:
            return super().get_throttles()
        return []

    def get(self, request, pk):
        track = _track(pk)
        _check_access(track, request)
        payload, source, etag = _payload(track, request.user)
        if etag and (request.headers.get("If-None-Match") or "").strip().strip('"') == etag:
            response = Response(status=status.HTTP_304_NOT_MODIFIED)
            response["ETag"] = etag
            return response
        response = Response(
            {
                "lyrics": payload,
                "source": source if payload else None,
                "etag": etag,
            }
        )
        if etag:
            response["ETag"] = etag
        return response

    def put(self, request, pk):
        track = _track(pk)
        _check_access(track, request)
        serializer = LyricsWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        _current, _source, etag = _payload(track, request.user)
        if_match = (request.headers.get("If-Match") or "").strip().strip('"')
        if if_match and etag and if_match != etag:
            current, source, current_etag = _payload(track, request.user)
            return Response(
                {
                    "code": "lyrics_conflict",
                    "detail": "Lyrics changed on the server.",
                    "lyrics": current,
                    "source": source,
                    "etag": current_etag,
                },
                status=status.HTTP_409_CONFLICT,
            )

        try:
            overlay = save_user_lyrics(
                track=track,
                account=request.user,
                content=data["content"],
                origin=data.get("origin", UserLyrics.Origin.EDITED),
            )
        except ValidationError as exc:
            return Response(
                {
                    "code": "invalid_lyrics",
                    "detail": "; ".join(exc.messages),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        payload = serialize_lyrics(overlay, source="user")
        new_etag = lyrics_etag(overlay)
        response = Response(
            {
                "lyrics": payload,
                "source": "user",
                "etag": new_etag,
            }
        )
        response["ETag"] = new_etag
        return response

    def delete(self, request, pk):
        track = _track(pk)
        _check_access(track, request)
        delete_user_lyrics(track=track, account=request.user)
        payload, source, etag = _payload(track, request.user)
        response = Response(
            {
                "lyrics": payload,
                "source": source if payload else None,
                "etag": etag,
            }
        )
        if etag:
            response["ETag"] = etag
        return response


class LyricsUploadView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "lyrics_write"

    def post(self, request, pk):
        track = _track(pk)
        _check_access(track, request)
        upload = request.FILES.get("file")
        if upload is None:
            return Response(
                {"code": "missing_file", "detail": "A .lrc or .txt file is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        raw = upload.read(MAX_LRC_BYTES + 1)
        if len(raw) > MAX_LRC_BYTES:
            return Response(
                {"code": "lyrics_too_large", "detail": "Lyrics file is too large."},
                status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )
        try:
            content = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                content = raw.decode("latin-1")
            except UnicodeDecodeError:
                return Response(
                    {"code": "invalid_encoding", "detail": "Lyrics must be UTF-8 text."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        try:
            overlay = save_user_lyrics(
                track=track,
                account=request.user,
                content=content,
                origin=UserLyrics.Origin.UPLOADED,
            )
        except ValidationError as exc:
            return Response(
                {"code": "invalid_lyrics", "detail": "; ".join(exc.messages)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        payload = serialize_lyrics(overlay, source="user")
        etag = lyrics_etag(overlay)
        response = Response(
            {"lyrics": payload, "source": "user", "etag": etag},
            status=status.HTTP_201_CREATED,
        )
        response["ETag"] = etag
        return response


class LyricsRefreshView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "lyrics_write"

    def post(self, request, pk):
        track = _track(pk)
        _check_access(track, request)
        from .tasks import refresh_lyrics

        try:
            refresh_lyrics.delay(str(track.id))
            queued = True
        except Exception:  # noqa: BLE001 - broker optional in local dev
            refresh_lyrics(str(track.id))
            queued = False

        active = get_active_lyrics(track)
        return Response(
            {
                "status": "queued" if queued else "completed",
                "has_lyrics": active is not None,
                "version": active.version_number if active else None,
            },
            status=status.HTTP_202_ACCEPTED if queued else status.HTTP_200_OK,
        )


class LyricsStatusView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        track = _track(pk)
        _check_access(track, request)
        payload, source, etag = _payload(track, request.user)
        canonical = get_active_lyrics(track)
        return Response(
            {
                "status": "ready" if payload else "missing",
                "source": source if payload else None,
                "has_canonical": canonical is not None,
                "canonical_version": canonical.version_number if canonical else None,
                "etag": etag,
            }
        )
