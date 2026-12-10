import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("moderation", "0001_initial"),
        ("catalog", "0003_track_split"),
    ]

    operations = [
        migrations.RemoveIndex(model_name="report", name="report_song_status_idx"),
        migrations.AlterField(
            model_name="report",
            name="song",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="reports",
                to="catalog.track",
            ),
        ),
        migrations.RenameField(model_name="report", old_name="song", new_name="track"),
        migrations.AlterField(
            model_name="moderationaction",
            name="song",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="moderation_actions",
                to="catalog.track",
            ),
        ),
        migrations.RenameField(
            model_name="moderationaction", old_name="song", new_name="track"
        ),
        migrations.AddIndex(
            model_name="report",
            index=models.Index(
                fields=["track", "status"], name="report_song_status_idx"
            ),
        ),
    ]
