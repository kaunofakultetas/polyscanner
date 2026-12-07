############################################################
#  [*] 0011 — WalletStats without insider_score
#
#  The column was NULL in every row by design: research/
#  traders found no insider signal worth a score. The
#  nightly rebuild copies the live table's columns (CREATE
#  TABLE … LIKE), so it must not run while this applies —
#  a rebuild started before would swap the column back in.
#  lock_timeout keeps the drop from queueing in front of the
#  API's reads for more than 10 s (rerun migrate then).
############################################################


from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("analytics", "0010_ledgerfix"),
    ]

    operations = [
        migrations.RunSQL(sql="SET LOCAL lock_timeout = '10s'", reverse_sql=migrations.RunSQL.noop),
        migrations.RemoveField(model_name="walletstats", name="insider_score"),
    ]
