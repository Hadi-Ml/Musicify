import shutil
from pathlib import Path

import pytest
from django.test import override_settings

from apps.catalog.embedding import read_embedded_lyrics
from apps.catalog.exports import export_lyrics_audio, render_lrc_export
from apps.catalog.models import AudioBlob, AudioFile
from apps.catalog.tasks import embed_audio_file
from apps.lyrics.models import UserLyrics
from apps.lyrics.services import create_lyrics_version

REPO_ROOT = Path(__file__).resolve().parents[4]
DEMO_MP3 = REPO_ROOT / "samples" / "demo" / "word-sync.mp3"
WORD_LRC = "[00:01.20]<00:01.20>Musicify <00:02.71>brings\n[00:03.00]<00:03.00>lyrics"


@pytest.fixture
def media_root(tmp_path):
    root = tmp_path / "media"
    (root / "songs").mkdir(parents=True)
    shutil.copyfile(DEMO_MP3, root / "songs" / "track.mp3")
    return root


@pytest.fixture
def audio(song, media_root):
    blob = AudioBlob.objects.create(
        sha256="0" * 64,
        storage_path="songs/track.mp3",
        format=AudioBlob.Format.MP3,
        size_bytes=(media_root / "songs" / "track.mp3").stat().st_size,
        duration_ms=0,
    )
    return AudioFile.objects.create(track=song, blob=blob)


def test_export_writes_tags_without_touching_canonical_audio(song, audio, media_root):
    create_lyrics_version(track=song, lrc_text=WORD_LRC, source="provider")
    original = (media_root / "songs" / "track.mp3").read_bytes()

    with override_settings(MEDIA_ROOT=media_root):
        result = embed_audio_file(str(audio.id))

    assert result["status"] == "exported"
    exported = Path(result["path"])
    assert exported.is_file()
    assert exported.parent == media_root / "exports"
    assert read_embedded_lyrics(exported)["lyrics"] == render_lrc_export(song, WORD_LRC)

    # The shared blob is immutable: the canonical file keeps its bytes.
    assert (media_root / "songs" / "track.mp3").read_bytes() == original
    audio.refresh_from_db()
    assert audio.blob.sha256 == "0" * 64


def test_export_uses_the_users_latest_lyrics_when_requested(
    song, audio, media_root, user
):
    create_lyrics_version(track=song, lrc_text=WORD_LRC, source="provider")
    UserLyrics.objects.create(
        track=song,
        account=user,
        lrc_text="[00:05.00]My latest edit",
        format="lrc",
        origin=UserLyrics.Origin.EDITED,
    )

    with override_settings(MEDIA_ROOT=media_root):
        result = embed_audio_file(str(audio.id))

    # The task is canonical-only; user overlays must opt in explicitly.
    assert read_embedded_lyrics(Path(result["path"]))["lyrics"] == render_lrc_export(
        song, WORD_LRC
    )

    with override_settings(MEDIA_ROOT=media_root):
        mine = export_lyrics_audio(song, account=user, version="mine")

    assert read_embedded_lyrics(mine)["lyrics"] == render_lrc_export(
        song, "[00:05.00]My latest edit"
    )


def test_export_is_cached_and_idempotent(song, audio, media_root):
    create_lyrics_version(track=song, lrc_text=WORD_LRC, source="provider")

    with override_settings(MEDIA_ROOT=media_root):
        first = embed_audio_file(str(audio.id))
        second = embed_audio_file(str(audio.id))

    assert first["path"] == second["path"]


def test_export_reports_missing_lyrics(audio, media_root):
    with override_settings(MEDIA_ROOT=media_root):
        result = embed_audio_file(str(audio.id))
    assert result["status"] == "failed"
    assert result["code"] == "no_lyrics"


def test_export_reports_missing_file(song, media_root):
    blob = AudioBlob.objects.create(
        sha256="1" * 64,
        storage_path="songs/gone.mp3",
        format=AudioBlob.Format.MP3,
        size_bytes=1,
        duration_ms=0,
    )
    audio = AudioFile.objects.create(track=song, blob=blob)
    create_lyrics_version(track=song, lrc_text=WORD_LRC, source="provider")

    with override_settings(MEDIA_ROOT=media_root):
        result = embed_audio_file(str(audio.id))
    assert result["status"] == "failed"
    assert result["code"] == "file_missing"
