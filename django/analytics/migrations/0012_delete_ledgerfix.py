############################################################
#  [*] 0012 — the fee corrections are applied: LedgerFix goes
#
#  net_ledger_fees folded the corrections it had collected
#  into WalletMarket and deleted them; this drops the empty
#  table, the work table the command keeps until it is done
#  (and the two it drops itself, should a run have died
#  before that), and its two flag rows: ledger_net_fees,
#  which the hook no longer reads (it always folds net), and
#  ledger_fee_fix, the command's record.
#
#  Refuses to run while LedgerFix still holds a correction —
#  dropping it then would lose those fees from every PnL.
#  The DROP needs the table's ACCESS EXCLUSIVE lock;
#  lock_timeout gives up after 10 s (rerun migrate then).
############################################################


from django.db import migrations


DROP_LEFTOVERS_SQL = """
    DELETE FROM analytics_analyticsstate WHERE name IN ('ledger_net_fees', 'ledger_fee_fix');
    DROP TABLE IF EXISTS analytics_feefix, analytics_feefix_rest, analytics_feefix_skip;
"""








############################################################
# require_drained
############################################################
#
# Stops the migration while any correction is still waiting.
#
# Used by:
#   - Migration (below)
############################################################

def require_drained(apps, schema_editor):
    with schema_editor.connection.cursor() as cur:
        cur.execute("SELECT EXISTS (SELECT 1 FROM analytics_ledgerfix)")
        if cur.fetchone()[0]:
            raise RuntimeError("analytics_ledgerfix still holds corrections — let net_ledger_fees finish first")








class Migration(migrations.Migration):

    dependencies = [
        ("analytics", "0011_remove_walletstats_insider_score"),
    ]

    operations = [
        migrations.RunSQL(sql="SET LOCAL lock_timeout = '10s'", reverse_sql=migrations.RunSQL.noop),
        migrations.RunPython(require_drained, migrations.RunPython.noop),
        migrations.DeleteModel(name="LedgerFix"),
        migrations.RunSQL(sql=DROP_LEFTOVERS_SQL, reverse_sql=migrations.RunSQL.noop),
    ]
