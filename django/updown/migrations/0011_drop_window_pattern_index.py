############################################################
#  [*] 0011 — the window key's pattern-ops twin goes
#
#  Django gave the varchar primary key of updown_window a
#  second, varchar_pattern_ops index for LIKE 'prefix%'
#  queries. Nothing searches condition ids by prefix: its
#  5.4 billion scans (to 2026-11-03) are equality lookups,
#  which the primary key's own index serves the same — the
#  same column, the same 81 MB. Dropped like the catalog's
#  twins (polyscanner 0015). Django's state still lists it,
#  so a later AlterField of the key may recreate it. The
#  reverse rebuilds it.
############################################################


from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("updown", "0010_code_checks"),
    ]

    operations = [
        migrations.RunSQL(
            sql="DROP INDEX updown_window_condition_id_3509836d_like",
            reverse_sql="CREATE INDEX updown_window_condition_id_3509836d_like"
                        " ON updown_window (condition_id varchar_pattern_ops)",
        ),
    ]
