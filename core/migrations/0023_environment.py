import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0022_noteclear")]
    operations = [
        migrations.CreateModel(
            name="EnvSummary",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                    ("consent", models.JSONField(blank=True, default=dict)), ("series", models.JSONField(blank=True, default=dict)), ("metrics", models.JSONField(blank=True, default=dict)),
                    ("status", models.CharField(default="recording", max_length=12)), ("updated_at", models.DateTimeField(auto_now=True)),
                    ("session", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="env", to="core.session"))],
        ),
        migrations.CreateModel(
            name="EnvEvent",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                    ("cid", models.CharField(max_length=40)), ("kind", models.CharField(max_length=32)), ("source", models.CharField(max_length=10)),
                    ("severity", models.CharField(default="info", max_length=8)), ("confidence", models.FloatField(default=0.0)), ("start_s", models.FloatField(default=0.0)),
                    ("end_s", models.FloatField(blank=True, null=True)), ("description", models.CharField(blank=True, max_length=300)), ("meta", models.JSONField(blank=True, default=dict)),
                    ("created_at", models.DateTimeField(auto_now_add=True)), ("updated_at", models.DateTimeField(auto_now=True)),
                    ("session", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="env_events", to="core.session"))],
            options={"ordering": ["start_s", "id"]},
        ),
        migrations.AddConstraint(model_name="envevent", constraint=models.UniqueConstraint(fields=("session", "cid"), name="uniq_envevent_cid")),
        migrations.AddIndex(model_name="envevent", index=models.Index(fields=["session", "start_s"], name="envevent_sess_start")),
    ]
