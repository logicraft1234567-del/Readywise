import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL), ("core", "0022_noteclear")]
    operations = [
        migrations.AddField(model_name="timeslot", name="room_code", field=models.CharField(blank=True, db_index=True, default="", max_length=14)),
        migrations.CreateModel(
            name="TeamMessage",
            fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("text", models.TextField()), ("kind", models.CharField(default="msg", max_length=4)),
                    ("created", models.DateTimeField(auto_now_add=True)),
                    ("user", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="team_messages", to=settings.AUTH_USER_MODEL)),
                    ("workspace", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="chat", to="core.workspace"))],
            options={"ordering": ["id"]},
        ),
    ]
