############################################################
#  [*] 0008 — a window belongs to its market and its creator
#
#  updown_window named its catalog market and its creator's
#  account by value only — condition_id is the market's
#  condition_id, creator the account's sender — with nothing
#  in the database to hold it (0 orphans on production on
#  2026-11-03). Both become real foreign keys:
#
#    condition — the primary key, now a one-to-one key to
#                polyscanner_market.condition_id (PROTECT);
#                the column keeps its name condition_id,
#                which every raw-SQL join of the app uses
#    creator   — a key to updown_account.sender (PROTECT,
#                NULL without a userOp sender), with no
#                index of its own: updown_window_creator_ts
#                leads with it
#
#  The state half renames the primary key field (Django
#  cannot tell the rename from a new field) and declares
#  both keys; the database half is exactly the two ADD
#  CONSTRAINT statements Django's own AlterField emits for
#  them (sqlmigrate) — the names it gives them, DEFERRABLE
#  INITIALLY DEFERRED like every Django foreign key, checked
#  at commit. Adding them checks every row against its
#  parent (index-only probes, seconds) under a SHARE ROW
#  EXCLUSIVE lock on updown_window, polyscanner_market and
#  updown_account, which keeps writers out meanwhile — so it
#  runs with ingestion paused. The identify job already
#  writes in the order the keys need: windows only for
#  markets the catalog holds, and a creator's account row
#  before its windows, in the same transaction
#  (windows.process_cluster). The reverse drops the two
#  constraints.
############################################################


import django.db.models.deletion
from django.db import migrations, models


FOREIGN_KEYS_SQL = """
    ALTER TABLE updown_window
        ADD CONSTRAINT updown_window_condition_id_3509836d_fk_polyscann
            FOREIGN KEY (condition_id) REFERENCES polyscanner_market (condition_id) DEFERRABLE INITIALLY DEFERRED,
        ADD CONSTRAINT updown_window_creator_9422d039_fk_updown_account_sender
            FOREIGN KEY (creator) REFERENCES updown_account (sender) DEFERRABLE INITIALLY DEFERRED;
"""

DROP_FOREIGN_KEYS_SQL = """
    ALTER TABLE updown_window
        DROP CONSTRAINT updown_window_condition_id_3509836d_fk_polyscann,
        DROP CONSTRAINT updown_window_creator_9422d039_fk_updown_account_sender;
"""


class Migration(migrations.Migration):

    dependencies = [
        ("updown", "0007_window_settled"),
        ("polyscanner", "0014_tape_stub_markets"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.RenameField(model_name="updownwindow", old_name="condition_id", new_name="condition"),
                migrations.AlterField(
                    model_name="updownwindow",
                    name="condition",
                    field=models.OneToOneField(db_column="condition_id", on_delete=django.db.models.deletion.PROTECT,
                                               primary_key=True, related_name="updown_window", serialize=False,
                                               to="polyscanner.market", to_field="condition_id"),
                ),
                migrations.AlterField(
                    model_name="updownwindow",
                    name="creator",
                    field=models.ForeignKey(blank=True, db_column="creator", db_index=False, null=True,
                                            on_delete=django.db.models.deletion.PROTECT,
                                            related_name="created_windows", to="updown.updownaccount"),
                ),
            ],
            database_operations=[
                migrations.RunSQL(sql=FOREIGN_KEYS_SQL, reverse_sql=DROP_FOREIGN_KEYS_SQL),
            ],
        ),
    ]
