############################################################
#  [*] 0014 — a catalog row for every traded market
#
#  148 markets the tape traded (2026-02-18 to 04-28) never
#  reached the catalog: neither the markets.parquet seed nor
#  the range on-chain discovery scanned holds them. Their
#  MarketStats, WalletMarket and markout rows name condition
#  ids the catalog does not know, so the market page of each
#  such position is a 404 and no reference from those tables
#  to the catalog could ever be declared.
#
#  Each gets a stub row, source 'tape': nothing known but the
#  condition id — no question, description, outcomes, ids or
#  event, and open (no resolution is known either). Should a
#  discovery scan ever meet the market, its merge fills the
#  stub and makes it a chain row.
#
#  The traded markets are those MarketStats holds: the
#  ingestion hook and the bootstrap fold every attributed
#  fill into it, and WalletMarket and the markouts only ever
#  name markets it names. Idempotent. The reverse keeps the
#  stubs — harmless, and later rows may reference them.
############################################################


from django.db import migrations, models


STUBS_SQL = """
    INSERT INTO polyscanner_market (condition_id, source, slug, question, description, outcomes, closed, neg_risk,
                                    question_id, oracle, created_block, gamma_id, event_id, created_at, updated_at)
    SELECT s.condition_id, 'tape', '', '', '', '[]'::jsonb, false, false, '', '', NULL, '', NULL, now(), now()
    FROM analytics_marketstats s
    WHERE NOT EXISTS (SELECT 1 FROM polyscanner_market m WHERE m.condition_id = s.condition_id)
    ON CONFLICT (condition_id) DO NOTHING
"""


class Migration(migrations.Migration):

    dependencies = [
        ("polyscanner", "0013_drop_trades_gamma_ids"),
        ("analytics", "0012_delete_ledgerfix"),
    ]

    operations = [
        migrations.AlterField(
            model_name="market",
            name="source",
            field=models.CharField(
                choices=[("gamma", "Gamma API / markets.parquet"), ("chain", "On-chain discovery"),
                         ("tape", "Traded on the tape, in neither catalog source")],
                default="gamma",
                max_length=16,
            ),
        ),
        migrations.RunSQL(sql=STUBS_SQL, reverse_sql=migrations.RunSQL.noop),
    ]
