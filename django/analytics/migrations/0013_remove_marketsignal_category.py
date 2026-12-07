############################################################
#  [*] 0013 — the scanner reads a market's category where it
#  lives
#
#  MarketSignal kept a copy of MarketStats.category, taken at
#  each hourly rebuild. The scanner now joins MarketStats for
#  it (analytics/api/signals_views.py), so the copy goes. A
#  metadata-only column drop; the reverse adds it back empty
#  — the next hourly refresh_signals rebuild would refill it
#  under the old code.
############################################################


from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("analytics", "0012_delete_ledgerfix"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="marketsignal",
            name="category",
        ),
    ]
