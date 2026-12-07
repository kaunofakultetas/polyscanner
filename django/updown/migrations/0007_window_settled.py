############################################################
#  [*] 0007 — settled starts
#
#  updown_window.settled: a flagged (ambiguous) window whose
#  start was re-derived from its chain resolution time
#  (updown/windows.py settle_flagged). Additive: one column
#  with a database default (rows inserted by raw SQL get it).
############################################################


from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("updown", "0006_efficiency"),
    ]

    operations = [
        migrations.AddField(
            model_name="updownwindow",
            name="settled",
            field=models.BooleanField(db_default=False, default=False),
        ),
    ]
