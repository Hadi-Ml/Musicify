import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0003_track_split"),
        ("lyrics", "0002_lyrics_provider_name"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="lyrics", name="unique_active_lyrics_per_song"
        ),
        migrations.RemoveConstraint(
            model_name="lyrics", name="unique_lyrics_version_per_song"
        ),
        migrations.AlterField(
            model_name="lyrics",
            name="song",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="lyrics_versions",
                to="catalog.track",
            ),
        ),
        migrations.RenameField(model_name="lyrics", old_name="song", new_name="track"),
        migrations.AddConstraint(
            model_name="lyrics",
            constraint=models.UniqueConstraint(
                condition=Q(("is_active", True)),
                fields=("track",),
                name="unique_active_lyrics_per_song",
            ),
        ),
        migrations.AddConstraint(
            model_name="lyrics",
            constraint=models.UniqueConstraint(
                fields=("track", "version_number"),
                name="unique_lyrics_version_per_song",
            ),
        ),
        migrations.AlterField(
            model_name="lyrics",
            name="source",
            field=models.CharField(
                choices=[
                    ("provider", "Provider"),
                    ("whisper", "Whisper"),
                    ("manual", "Manual"),
                    ("embedded", "Embedded in audio"),
                ],
                max_length=16,
            ),
        ),
        migrations.CreateModel(
            name="UserLyrics",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("lrc_text", models.TextField()),
                ("format", models.CharField(default="lrc", max_length=16)),
                ("origin", models.CharField(choices=[("edited", "Edited in the player"), ("uploaded", "Uploaded file"), ("restored", "Restored")], default="edited", max_length=16)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("account", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="lyrics_overlays", to=settings.AUTH_USER_MODEL)),
                ("base_version", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="overlays", to="lyrics.lyrics")),
                ("track", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="user_lyrics", to="catalog.track")),
            ],
            options={"ordering": ["-updated_at"]},
        ),
        migrations.AddConstraint(
            model_name="userlyrics",
            constraint=models.UniqueConstraint(fields=("track", "account"), name="unique_user_lyrics_per_track"),
        ),
        migrations.CreateModel(
            name="LyricsCacheEntry",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("track_key", models.CharField(db_index=True, max_length=160)),
                ("cache_version", models.CharField(default="v1", max_length=32)),
                ("status", models.CharField(choices=[("hit", "Hit"), ("miss", "Miss"), ("instrumental", "Instrumental")], max_length=16)),
                ("content", models.TextField(blank=True, default="")),
                ("format", models.CharField(blank=True, default="", max_length=16)),
                ("provider_name", models.CharField(blank=True, default="", max_length=40)),
                ("fetched_at", models.DateTimeField(auto_now_add=True)),
                ("stale_after", models.DateTimeField(blank=True, null=True)),
            ],
            options={"ordering": ["-fetched_at"]},
        ),
        migrations.AddConstraint(
            model_name="lyricscacheentry",
            constraint=models.UniqueConstraint(fields=("track_key", "cache_version"), name="unique_lyrics_cache_entry"),
        ),
        migrations.AddIndex(
            model_name="lyricscacheentry",
            index=models.Index(fields=["track_key", "status"], name="lyricscache_key_status_idx"),
        ),
    ]
