############################################################
#  [*] 0012 — the catalog columns nothing reads
#
#  Market: the Gamma snapshot nobody reads (volume,
#  outcome_prices), the columns that hold one value in
#  every row (liquidity 0, tick_size 0.01, active true,
#  archived false, outcome_slot_count 2), clob_token_ids (a
#  copy of polyscanner_markettoken) and raw_data, plus
#  neg_risk_market_id — the group now lives on the event
#  (0011). Event: everything but its keys and title — the
#  seed left description, category, both dates, the flags,
#  volume, liquidity and raw_data empty in all 437,198 rows.
#
#  Dropping a column only edits the catalog, but it needs
#  each table's ACCESS EXCLUSIVE lock, which queues behind
#  every running reader and blocks every new one while it
#  waits: lock_timeout gives up after 10 s instead (rerun
#  migrate then). Runs after 0011 has moved the data out.
############################################################


from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("polyscanner", "0011_neg_risk_group_events"),
    ]

    operations = [
        migrations.RunSQL(sql="SET LOCAL lock_timeout = '10s'", reverse_sql=migrations.RunSQL.noop),
        *[migrations.RemoveField(model_name="market", name=name) for name in (
            "active", "archived", "clob_token_ids", "liquidity", "neg_risk_market_id", "outcome_prices",
            "outcome_slot_count", "raw_data", "tick_size", "volume",
        )],
        *[migrations.RemoveField(model_name="event", name=name) for name in (
            "active", "category", "closed", "description", "end_date", "liquidity", "neg_risk", "raw_data",
            "start_date", "volume",
        )],
    ]
