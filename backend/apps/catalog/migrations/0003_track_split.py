import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def backfill_blobs_and_memberships(apps, schema_editor):
    AudioFile = apps.get_model("catalog", "AudioFile")
    AudioBlob = apps.get_model("catalog", "AudioBlob")
    Track = apps.get_model("catalog", "Track")
    UserSong = apps.get_model("catalog", "UserSong")

    for audio in AudioFile.objects.all().iterator():
        blob, _ = AudioBlob.objects.get_or_create(
            sha256=audio.checksum_sha256,
            defaults={
                "storage_path": audio.storage_path,
                "format": audio.format,
                "size_bytes": audio.size_bytes,
                "duration_ms": 0,
            },
        )
        audio.blob_id = blob.id
        audio.save(update_fields=["blob"])

    for track in Track.objects.all().iterator():
        if track.created_by_id:
            UserSong.objects.get_or_create(
                account_id=track.created_by_id,
                track_id=track.id,
                defaults={"source": "saved"},
            )
        if not track.track_key:
            track.track_key = f"legacy:{track.id}"
        if not track.slug:
            track.slug = f"track-{str(track.id)[:8]}"
        track.save(update_fields=["track_key", "slug"])


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0002_remove_song_song_source_type_matches_spotify_url_and_more"),
        ("analytics", "0001_initial"),
        ("moderation", "0001_initial"),
        ("lyrics", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Artwork",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("sha256", models.CharField(db_index=True, max_length=64, unique=True)),
                ("storage_path", models.CharField(max_length=1024)),
                ("mime", models.CharField(default="image/jpeg", max_length=80)),
                ("size_bytes", models.PositiveBigIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="AudioBlob",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("sha256", models.CharField(db_index=True, max_length=64, unique=True)),
                ("storage_path", models.CharField(max_length=1024)),
                ("format", models.CharField(choices=[("mp3", "MP3"), ("wav", "WAV")], max_length=8)),
                ("size_bytes", models.PositiveBigIntegerField()),
                ("duration_ms", models.PositiveBigIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.RemoveConstraint(
            model_name="songartist", name="unique_artist_per_song"
        ),
        migrations.RemoveIndex(
            model_name="sharelink", name="sharelink_song_revoked_idx"
        ),
        migrations.RemoveIndex(
            model_name="song", name="song_owner_created_idx"
        ),
        migrations.RenameModel(old_name="Song", new_name="Track"),
        migrations.RenameModel(old_name="SongArtist", new_name="TrackArtist"),
        migrations.AlterField(
            model_name="trackartist",
            name="song",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="song_artists",
                to="catalog.track",
            ),
        ),
        migrations.AlterField(
            model_name="audiofile",
            name="song",
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="audio_file",
                to="catalog.track",
            ),
        ),
        migrations.AlterField(
            model_name="sharelink",
            name="song",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="share_links",
                to="catalog.track",
            ),
        ),
        migrations.RenameField(model_name="trackartist", old_name="song", new_name="track"),
        migrations.RenameField(model_name="audiofile", old_name="song", new_name="track"),
        migrations.RenameField(model_name="sharelink", old_name="song", new_name="track"),
        migrations.RenameField(model_name="track", old_name="owner", new_name="created_by"),
        migrations.AddConstraint(
            model_name="trackartist",
            constraint=models.UniqueConstraint(
                fields=("track", "artist"), name="unique_artist_per_song"
            ),
        ),
        migrations.AddIndex(
            model_name="sharelink",
            index=models.Index(
                fields=["track", "revoked"], name="sharelink_song_revoked_idx"
            ),
        ),
        migrations.AddIndex(
            model_name="track",
            index=models.Index(
                fields=["created_by", "created_at"], name="song_owner_created_idx"
            ),
        ),
        migrations.AlterField(
            model_name="track",
            name="created_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="created_tracks",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="track",
            name="artwork",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="tracks",
                to="catalog.artwork",
            ),
        ),
        migrations.AddField(
            model_name="track",
            name="isrc",
            field=models.CharField(blank=True, db_index=True, default="", max_length=32),
        ),
        migrations.AddField(
            model_name="track",
            name="slug",
            field=models.SlugField(blank=True, max_length=180, null=True, unique=True),
        ),
        migrations.AddField(
            model_name="track",
            name="track_key",
            field=models.CharField(blank=True, db_index=True, max_length=160, null=True, unique=True),
        ),
        migrations.AddField(
            model_name="track",
            name="visibility",
            field=models.CharField(
                choices=[("public", "Public"), ("unlisted", "Unlisted"), ("private", "Private")],
                db_index=True,
                default="unlisted",
                max_length=16,
            ),
        ),
        migrations.CreateModel(
            name="UserSong",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("source", models.CharField(choices=[("upload", "Upload"), ("import", "Import"), ("saved", "Saved")], default="saved", max_length=16)),
                ("added_at", models.DateTimeField(auto_now_add=True)),
                ("account", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="library_songs", to=settings.AUTH_USER_MODEL)),
                ("track", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="user_songs", to="catalog.track")),
            ],
            options={"ordering": ["-added_at"]},
        ),
        migrations.AddConstraint(
            model_name="usersong",
            constraint=models.UniqueConstraint(fields=("account", "track"), name="unique_track_per_library"),
        ),
        migrations.AddIndex(
            model_name="usersong",
            index=models.Index(fields=["account", "added_at"], name="usersong_acct_added_idx"),
        ),
        migrations.AddField(
            model_name="audiofile",
            name="blob",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="audio_files",
                to="catalog.audioblob",
            ),
        ),
        migrations.RunPython(backfill_blobs_and_memberships, noop),
        migrations.AlterField(
            model_name="audiofile",
            name="blob",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="audio_files",
                to="catalog.audioblob",
            ),
        ),
        migrations.RemoveField(model_name="audiofile", name="format"),
        migrations.RemoveField(model_name="audiofile", name="size_bytes"),
        migrations.RemoveField(model_name="audiofile", name="storage_path"),
        migrations.RemoveField(model_name="audiofile", name="checksum_sha256"),
        migrations.AddIndex(
            model_name="track",
            index=models.Index(fields=["visibility", "created_at"], name="track_vis_created_idx"),
        ),
        migrations.AlterModelOptions(
            name="track",
            options={"ordering": ["-created_at"]},
        ),
    ]
