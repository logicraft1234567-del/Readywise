import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL), ("core", "0021_session_lobby")]
    operations = [migrations.CreateModel(
        name="NoteClear",
        fields=[("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")), ("sig", models.CharField(max_length=190)),
                ("created", models.DateTimeField(auto_now_add=True)), ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="cleared_notes", to=settings.AUTH_USER_MODEL))],
        options={"unique_together": {("user", "sig")}},
    )]
