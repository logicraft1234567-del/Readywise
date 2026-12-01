from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("core", "0025_align_finding_fields")]
    operations = [migrations.AddField(model_name="session", name="stages", field=models.JSONField(blank=True, default=list))]
