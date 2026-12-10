import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("analytics", "0001_initial"),
        ("catalog", "0003_track_split"),
    ]

    operations = [
        migrations.RemoveIndex(model_name="viewevent", name="viewevent_song_time_idx"),
        migrations.AlterField(
            model_name="viewevent",
            name="song",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="view_events",
                to="catalog.track",
            ),
        ),
        migrations.RenameField(model_name="viewevent", old_name="song", new_name="track"),
        migrations.AlterField(
            model_name="recommendation",
            name="song",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="recommendations",
                to="catalog.track",
            ),
        ),
        migrations.RenameField(
            model_name="recommendation", old_name="song", new_name="track"
        ),
        migrations.AddIndex(
            model_name="viewevent",
            index=models.Index(
                fields=["track", "viewed_at"], name="viewevent_song_time_idx"
            ),
        ),
    ]
