# The ledger_net_fees flag (analytics/deltas.py): a live
# ledger was folded gross of fees — net_ledger_fees nets it
# and turns the flag on; a fresh one is folded net from the
# start (bootstrap_analytics' catch-up turns it on too)

from django.db import migrations


def create_flag(apps, schema_editor):
    State = apps.get_model("analytics", "AnalyticsState")
    live = State.objects.filter(name="aggregates_ready", enabled=True).exists()
    State.objects.get_or_create(name="ledger_net_fees", defaults={"enabled": not live})


def drop_flag(apps, schema_editor):
    apps.get_model("analytics", "AnalyticsState").objects.filter(name="ledger_net_fees").delete()


class Migration(migrations.Migration):

    dependencies = [
        ('analytics', '0008_markouts'),
    ]

    operations = [
        migrations.RunPython(create_flag, drop_flag),
    ]
