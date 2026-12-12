import hashlib
import mimetypes
import re
import shutil
import unicodedata
import uuid
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.text import slugify
from mutagen import File
from mutagen.id3 import ID3

from apps.accounts.constants import AccountRole, AccountStatus
from apps.core.models import AuditLog, Notification
from apps.moderation.models import ModerationAction

from .genres import clean_genre
from .home import invalidate_home_feed
from .models import (
    Artwork,
    Artist,
    AudioBlob,
    AudioFile,
    Genre,
    Track,
    TrackArtist,
    UserSong,
)

SYSTEM_ACCOUNT_EMAIL = "system@musicify.local"
BYTES_PER_MB = 1024 * 1024


class UploadError(Exception):
    code = "upload_error"
    status_code = 400

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class UploadDisabled(UploadError):
    code = "upload_disabled"
    status_code = 403


class UploadTooLarge(UploadError):
    code = "upload_too_large"
    status_code = 413


class UnsupportedAudio(UploadError):
    code = "unsupported_audio"
    status_code = 415


class QuotaExceeded(UploadError):
    code = "quota_exceeded"
    status_code = 429


def normalize_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").casefold()
    value = re.sub(r"\([^)]*\)|\[[^]]*\]", " ", value)
    value = re.sub(r"\b(feat|ft|featuring)\.?\b", " ", value)
    value = re.sub(r"[^\w\s]", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def make_track_key(
    *,
    title: str,
    artist: str,
    album: str = "",
    duration_sec: int = 0,
    isrc: str = "",
    spotify_id: str = "",
) -> str:
    """Canonical identity for cross-user lyric reuse."""
    if isrc:
        return f"isrc:{isrc.upper()}"
    if spotify_id:
        return f"spotify:{spotify_id}"
    bucket = round(max(0, duration_sec) / 2) * 2
    payload = "|".join(
        [normalize_text(title), normalize_text(artist), normalize_text(album), str(bucket)]
    )
    return "fp:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:48]


def unique_slug(title: str, *, track_key: str = "") -> str:
    base = slugify(title)[:120] or "track"
    suffix = hashlib.sha256((track_key or str(uuid.uuid4())).encode()).hexdigest()[:8]
    return f"{base}-{suffix}"


def audio_payload_sha256(path: Path) -> str:
    """Hash MP3/WAV content while ignoring ID3v2/ID3v1 metadata."""
    data = path.read_bytes()
    start = 0
    if data.startswith(b"ID3") and len(data) >= 10:
        size = (
            (data[6] & 0x7F) << 21
            | (data[7] & 0x7F) << 14
            | (data[8] & 0x7F) << 7
            | (data[9] & 0x7F)
        )
        start = 10 + size
    end = len(data)
    if data[end - 128 : end - 125] == b"TAG":
        end -= 128
    return hashlib.sha256(data[start:end]).hexdigest()


def safe_filename(name: str, *, fallback: str = "audio.mp3") -> str:
    name = Path(name or fallback).name
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name).strip(" .")
    return name or fallback


def store_audio_blob(source: Path, *, move: bool = False) -> AudioBlob:
    """Copy or move a file into the content-addressed media store."""
    sha = audio_payload_sha256(source)
    existing = AudioBlob.objects.filter(sha256=sha).first()
    if existing is not None:
        if move and source.resolve() != resolve_storage_path(existing.storage_path):
            source.unlink(missing_ok=True)
        return existing

    suffix = source.suffix.lower()
    fmt = AudioBlob.Format.WAV if suffix == ".wav" else AudioBlob.Format.MP3
    relative = Path("audio") / sha[:2] / f"{sha}{suffix or '.mp3'}"
    target = Path(settings.MEDIA_ROOT) / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    if move:
        shutil.move(str(source), target)
    else:
        shutil.copy2(source, target)

    duration_ms = 0
    try:
        audio = File(target)
        if audio is not None and audio.info is not None:
            duration_ms = int(round(audio.info.length * 1000))
    except Exception:  # noqa: BLE001 - duration is advisory
        pass

    return AudioBlob.objects.create(
        sha256=sha,
        storage_path=str(relative),
        format=fmt,
        size_bytes=target.stat().st_size,
        duration_ms=duration_ms,
    )


def resolve_storage_path(storage_path: str) -> Path:
    path = Path(storage_path)
    if path.is_absolute():
        return path
    return Path(settings.MEDIA_ROOT) / path


def extract_artwork(source: Path) -> Artwork | None:
    """Persist the first embedded APIC frame in the content-addressed store."""
    try:
        tags = ID3(source)
        pictures = tags.getall("APIC")
    except Exception:  # noqa: BLE001 - tagless files are valid
        return None
    if not pictures:
        return None

    picture = pictures[0]
    data = picture.data
    sha = hashlib.sha256(data).hexdigest()
    existing = Artwork.objects.filter(sha256=sha).first()
    if existing is not None:
        return existing

    mime = picture.mime or "image/jpeg"
    extension = mimetypes.guess_extension(mime) or ".jpg"
    relative = Path("artwork") / sha[:2] / f"{sha}{extension}"
    target = Path(settings.MEDIA_ROOT) / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return Artwork.objects.create(
        sha256=sha,
        storage_path=str(relative),
        mime=mime,
        size_bytes=len(data),
    )


@dataclass
class AudioMetadata:
    title: str
    artist: str
    album: str
    genre: str
    duration_sec: int
    isrc: str
    artwork: Artwork | None


def read_audio_metadata(path: Path, *, fallback_title: str = "") -> AudioMetadata:
    try:
        audio = File(path)
    except Exception as exc:  # noqa: BLE001
        raise UnsupportedAudio(f"Could not read audio metadata: {exc}") from exc
    if audio is None or not hasattr(audio, "info"):
        raise UnsupportedAudio("The uploaded file is not a supported audio file.")

    tags = audio.tags or {}

    def first(key: str) -> str:
        frame = tags.get(key)
        if frame is None:
            return ""
        if isinstance(frame, list):
            return str(frame[0]) if frame else ""
        return str(frame)

    title = first("TIT2") or fallback_title or path.stem
    artist = first("TPE1")
    album = first("TALB")
    genre = first("TCON")
    isrc = first("TSRC")
    duration_sec = int(round(getattr(audio.info, "length", 0) or 0))
    return AudioMetadata(
        title=title.strip(),
        artist=artist.strip(),
        album=album.strip(),
        genre=genre.strip(),
        duration_sec=max(0, duration_sec),
        isrc=isrc.strip(),
        artwork=extract_artwork(path),
    )


def _get_artist(name: str) -> Artist:
    artist = Artist.objects.filter(name__iexact=name).first()
    if artist is not None:
        return artist
    return Artist.objects.create(name=name)


def attach_artists(track: Track, names: list[str]) -> None:
    for index, name in enumerate(name for name in names if name.strip()):
        TrackArtist.objects.get_or_create(
            track=track,
            artist=_get_artist(name.strip()),
            defaults={
                "role": TrackArtist.Role.PRIMARY
                if index == 0
                else TrackArtist.Role.FEATURED
            },
        )


def _genre_objects(names: list[str]) -> tuple[list[Genre], list[str]]:
    objects: list[Genre] = []
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in names:
        for piece in re.split(r"[/;|]|\s+&\s+", raw or ""):
            name = clean_genre(piece)
            if name is None:
                continue
            key = name.casefold()
            if key in seen:
                continue
            seen.add(key)
            cleaned.append(name)
            genre = Genre.objects.filter(name__iexact=name).first()
            if genre is None:
                genre = Genre.objects.create(name=name)
            objects.append(genre)
    return objects, cleaned


def assign_genres(
    track: Track,
    names: list[str] | tuple[str, ...],
    *,
    primary: str = "",
    replace: bool = False,
) -> list[str]:
    """Attach cleaned genres to a track and mirror the primary name.

    Imports and metadata enrichment add genres without dropping a user's
    existing choice. ``replace`` is for explicit uploads where the submitted
    genre is the full set.
    """
    values = list(names)
    if primary:
        values.insert(0, primary)
    objects, cleaned = _genre_objects(values)
    if not objects:
        return []
    if replace:
        track.genres.set(objects)
    else:
        track.genres.add(*objects)

    chosen = clean_genre(primary) or cleaned[0]
    if chosen and track.genre != chosen:
        track.genre = chosen
        track.save(update_fields=["genre"])
    invalidate_home_feed()
    return cleaned


@transaction.atomic
def create_track(
    *,
    title: str,
    artist: str = "",
    artists: list[str] | None = None,
    album: str = "",
    genre: str = "",
    genres: list[str] | None = None,
    replace_genres: bool = False,
    duration_sec: int = 0,
    isrc: str = "",
    spotify_url: str = "",
    spotify_id: str = "",
    source_type: str = Track.SourceType.UPLOADED_FILE,
    visibility: str = Track.Visibility.UNLISTED,
    created_by=None,
    artwork: Artwork | None = None,
    artwork_url: str = "",
) -> tuple[Track, bool]:
    """Find or create the canonical track for a recording."""
    key = make_track_key(
        title=title,
        artist=artist or (artists[0] if artists else ""),
        album=album,
        duration_sec=duration_sec,
        isrc=isrc,
        spotify_id=spotify_id,
    )
    lookup = {"track_key": key}
    track = None
    if spotify_url:
        track = Track.objects.filter(spotify_track_url=spotify_url).first()
    if track is None:
        # An upload may already hold the canonical recording before its Spotify
        # identity is known; never create a second row and violate track_key.
        track = Track.objects.filter(**lookup).first()
    created = track is None
    if track is None:
        track = Track.objects.create(
            title=title or "Unknown track",
            album=album,
            genre=genre,
            duration_sec=max(0, duration_sec),
            isrc=isrc,
            track_key=key,
            slug=unique_slug(title or "track", track_key=key),
            source_type=source_type,
            visibility=visibility,
            spotify_track_url=spotify_url or None,
            created_by=created_by,
            artwork=artwork,
            artwork_url=artwork_url,
            moderation_status=Track.ModerationStatus.ACTIVE,
        )
    else:
        changed: list[str] = []
        for field, value in (
            ("title", title or track.title),
            ("album", album or track.album),
            ("genre", genre or track.genre),
            ("duration_sec", max(track.duration_sec, duration_sec)),
            ("isrc", isrc or track.isrc),
            ("artwork", artwork or track.artwork),
            ("artwork_url", artwork_url or track.artwork_url),
        ):
            if value and getattr(track, field) != value:
                setattr(track, field, value)
                changed.append(field)
        if spotify_url and not track.spotify_track_url:
            # A recording uploaded before its Spotify identity was known. The
            # check constraint requires a URL-bearing source_type once it is set.
            track.spotify_track_url = spotify_url
            changed.append("spotify_track_url")
            if track.source_type == Track.SourceType.UPLOADED_FILE:
                track.source_type = Track.SourceType.SPOTIFY_DOWNLOAD
                changed.append("source_type")
        if changed:
            track.save(update_fields=changed)

    attach_artists(track, artists or ([artist] if artist else []))
    requested_genres = list(genres or [])
    if genre:
        requested_genres.insert(0, genre)
    if not requested_genres and track.genre:
        requested_genres.append(track.genre)
    if requested_genres:
        assign_genres(
            track,
            requested_genres,
            primary=genre or track.genre,
            replace=replace_genres,
        )
    invalidate_home_feed()
    return track, created


@transaction.atomic
def attach_audio(track: Track, source: Path, *, move: bool = False) -> AudioFile:
    blob = store_audio_blob(source, move=move)
    audio, _ = AudioFile.objects.update_or_create(
        track=track, defaults={"blob": blob}
    )
    return audio


@transaction.atomic
def add_to_library(
    account, track: Track, *, source: str = UserSong.Source.SAVED
) -> UserSong:
    membership, created = UserSong.objects.get_or_create(
        account=account, track=track, defaults={"source": source}
    )
    if created:
        invalidate_home_feed()
    return membership


def used_bytes(account) -> int:
    return int(
        AudioBlob.objects.filter(
            audio_files__track__user_songs__account=account
        )
        .distinct()
        .aggregate(total=Sum("size_bytes"))["total"]
        or 0
    )


def quota_allows(account, additional_bytes: int) -> bool:
    quota_mb = account.upload_quota_mb
    if not quota_mb:
        return True
    return used_bytes(account) + additional_bytes <= quota_mb * BYTES_PER_MB


@transaction.atomic
def import_uploaded_file(
    *,
    account,
    source: Path,
    original_name: str = "",
    title: str = "",
    artist: str = "",
    album: str = "",
    genre: str = "",
    visibility: str = Track.Visibility.UNLISTED,
    move: bool = False,
) -> tuple[Track, AudioFile, UserSong]:
    """Validate an upload, deduplicate it and add it to the user's library."""
    suffix = source.suffix.lower()
    if suffix not in {".mp3", ".wav"}:
        raise UnsupportedAudio("Only MP3 and WAV files are supported.")
    if not source.is_file():
        raise UnsupportedAudio("The uploaded file could not be read.")

    size = source.stat().st_size
    max_mb = int(getattr(settings, "MAX_UPLOAD_MB", 100))
    if size > max_mb * BYTES_PER_MB:
        raise UploadTooLarge(f"Files larger than {max_mb} MB are not accepted.")
    if not quota_allows(account, size):
        raise QuotaExceeded("This upload would exceed your storage quota.")

    meta = read_audio_metadata(source, fallback_title=title or original_name)
    meta.title = (title or meta.title).strip() or "Unknown track"
    meta.artist = (artist or meta.artist).strip()
    meta.album = (album or meta.album).strip()
    meta.genre = (genre or meta.genre).strip()
    replace_genres = bool((genre or "").strip())

    track, _ = create_track(
        title=meta.title,
        artist=meta.artist,
        album=meta.album,
        genre=meta.genre,
        replace_genres=replace_genres,
        duration_sec=meta.duration_sec,
        isrc=meta.isrc,
        source_type=Track.SourceType.UPLOADED_FILE,
        visibility=visibility,
        created_by=account,
        artwork=meta.artwork,
    )
    # Only the first audio attachment becomes the canonical audio. A second
    # upload of the same recording still adds a library membership but does not
    # replace bytes another user may be streaming.
    audio = AudioFile.objects.filter(track=track).select_related("blob").first()
    if audio is None:
        audio = attach_audio(track, source, move=move)
    elif move:
        source.unlink(missing_ok=True)

    membership = add_to_library(account, track, source=UserSong.Source.UPLOAD)

    if (
        getattr(settings, "GENRE_LOOKUP_ENABLED", True)
        and not track.genres.exists()
    ):
        from django.db import transaction

        from .tasks import enrich_track_genres

        track_id = str(track.id)
        transaction.on_commit(lambda: enrich_track_genres.delay(track_id))
    return track, audio, membership


@transaction.atomic
def remove_song(*, song, admin, reason, triggered_by_report=None):
    """Remove a track from the public catalogue and cascade side-effects."""
    song = Track.objects.select_for_update().get(pk=song.pk)
    already_removed = song.moderation_status == Track.ModerationStatus.REMOVED

    if not already_removed:
        song.moderation_status = Track.ModerationStatus.REMOVED
        song.save(update_fields=["moderation_status"])

    song.share_links.filter(revoked=False).update(revoked=True)

    if already_removed:
        return song

    ModerationAction.objects.create(
        admin=admin,
        track=song,
        triggered_by_report=triggered_by_report,
        action_type=ModerationAction.ActionType.REMOVE_SONG,
        reason=reason,
    )
    AuditLog.objects.create(
        account=admin,
        action_type="track.removed",
        target_entity="Track",
        target_id=song.id,
        metadata_json={
            "reason": reason,
            "report_id": str(triggered_by_report.id) if triggered_by_report else None,
        },
    )
    if song.created_by_id:
        Notification.objects.create(
            account=song.created_by,
            type=Notification.Type.CONTENT_REMOVED,
            payload={"song_id": str(song.id), "title": song.title, "reason": reason},
        )
    invalidate_home_feed()
    return song


def revoke_share_links_for_song(song) -> int:
    """Idempotent safety net used by the post_save signal."""
    return song.share_links.filter(revoked=False).update(revoked=True)


def get_system_account():
    """Provenance owner for imported tracks."""
    from apps.accounts.models import Account

    email = getattr(settings, "SPOTIFY_IMPORT_OWNER_EMAIL", SYSTEM_ACCOUNT_EMAIL)
    account = Account.objects.filter(email=email).first()
    if account is not None:
        return account
    account = Account(
        email=email,
        display_name="Musicify Catalogue",
        role=AccountRole.ADMIN,
        status=AccountStatus.ACTIVE,
        email_verified=True,
        is_staff=False,
    )
    account.set_unusable_password()
    account.save()
    return account
