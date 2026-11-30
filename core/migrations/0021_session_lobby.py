from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0020_timeslot_countdown_ai")]
    operations = [migrations.AddField(model_name="session", name="lobby", field=models.JSONField(blank=True, default=dict))]
