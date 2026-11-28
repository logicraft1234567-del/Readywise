import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0019_identity_findings_asr'),
    ]

    operations = [
        migrations.AddField(model_name='timeslot', name='state', field=models.CharField(default='open', max_length=10)),
        migrations.AddField(model_name='timeslot', name='alts', field=models.JSONField(blank=True, default=dict)),
        migrations.AddField(model_name='timeslot', name='countdown_from', field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='timeslot', name='rung', field=models.JSONField(blank=True, default=list)),
        migrations.AddField(model_name='timeslot', name='ai', field=models.BooleanField(default=False)),
        migrations.AddField(model_name='timeslot', name='note', field=models.TextField(blank=True)),
        migrations.AddField(model_name='timeslot', name='parent', field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='children', to='core.timeslot')),
    ]
