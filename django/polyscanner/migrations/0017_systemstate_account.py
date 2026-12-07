############################################################
#  [*] 0017 — who flipped a switch, as a link to the account
#
#  The pause switches keep, like ops 0004's tables, the
#  e-mail of whoever flipped them as recorded then
#  (updated_by) and now also a nullable link to the account
#  (SET_NULL: deleting an account empties the link, the
#  e-mail stays). This backfills the link where an account's
#  e-mail matches case-insensitively, an exact match first;
#  the daemons' own rows (heartbeats, empty updated_by) link
#  nothing. On 2026-11-03 neither of production's two pause
#  rows matched an account. The reverse drops the column.
############################################################


import django.db.models.deletion
from django.db import migrations, models


LINK_SQL = """
    UPDATE polyscanner_systemstate s SET updated_by_account_id = (
        SELECT u.id FROM ops_systemuser u WHERE lower(u.email) = lower(s.updated_by)
        ORDER BY u.email = s.updated_by DESC, u.id LIMIT 1
    )
    WHERE s.updated_by <> ''
      AND EXISTS (SELECT 1 FROM ops_systemuser u WHERE lower(u.email) = lower(s.updated_by))
"""


class Migration(migrations.Migration):

    dependencies = [
        ("polyscanner", "0016_delete_tradeimportprogress"),
        ("ops", "0004_actor_links"),
    ]

    operations = [
        migrations.AddField(
            model_name="systemstate",
            name="updated_by_account",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                    to="ops.systemuser"),
        ),
        migrations.RunSQL(sql=LINK_SQL, reverse_sql=migrations.RunSQL.noop),
    ]
