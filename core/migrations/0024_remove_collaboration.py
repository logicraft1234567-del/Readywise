from django.db import migrations


class Migration(migrations.Migration):
    """ReadyWise is a solo preparation platform. This drops the multi-person tables and columns that earlier migrations created."""

    dependencies = [("core", "0023_environment")]

    operations = [
        migrations.RemoveField(model_name="preptask", name="assignee"),
        migrations.RemoveField(model_name="workspace", name="scheduled_at"),
        migrations.RemoveField(model_name="session", name="lobby"),
        migrations.DeleteModel(name="TimeSlot"),
        migrations.DeleteModel(name="TeamMember"),
    ]
