############################################################
#  [*] 0009 — a blend checkpoint is a child of its window
#
#  updown_checkpoint kept copies of its window's asset,
#  horizon and start (equal to updown_window's in 0 of
#  1,307,889 differing rows on production on 2026-11-03) and
#  named the window by value only. The copies go — with the
#  start index the panel read used, now served by the
#  window's own start index — and condition_id becomes a
#  foreign key to updown_window (the field `window`,
#  CASCADE in the ORM; 0 orphans). blend.build_panel and
#  read_panel take the three from the window from here on.
#
#  The state half is the rename to `window` and the new
#  field, the unique (condition_id, f) key re-declared on it
#  and the three fields and the index removed. The database
#  half is written out because Django's own operations would
#  do more than that: they would drop and rebuild the unique
#  key for the rename (a 241 MB index), and their reverse
#  cannot re-add the NOT NULL copies to a table with rows.
#  So forward: the FK (the statement Django's AlterField
#  emits, under its name, DEFERRABLE INITIALLY DEFERRED; one
#  anti-join of the two tables checks the existing rows),
#  then the index and the columns dropped (catalog only, no
#  rewrite); reverse: the FK dropped, the copies re-added
#  and filled from the window, NOT NULL again, the index
#  rebuilt. tests/test_migrations.py runs it both ways over
#  data.
############################################################


import django.db.models.deletion
from django.db import migrations, models


FORWARD_SQL = """
    ALTER TABLE updown_checkpoint
        ADD CONSTRAINT updown_checkpoint_condition_id_a9b51b57_fk_updown_wi
            FOREIGN KEY (condition_id) REFERENCES updown_window (condition_id) DEFERRABLE INITIALLY DEFERRED;
    DROP INDEX updown_checkpoint_start;
    ALTER TABLE updown_checkpoint DROP COLUMN asset, DROP COLUMN horizon, DROP COLUMN start;
"""

REVERSE_SQL = """
    ALTER TABLE updown_checkpoint DROP CONSTRAINT updown_checkpoint_condition_id_a9b51b57_fk_updown_wi;
    ALTER TABLE updown_checkpoint
        ADD COLUMN asset varchar(16), ADD COLUMN horizon varchar(8), ADD COLUMN start timestamp with time zone;
    UPDATE updown_checkpoint c SET asset = w.asset, horizon = w.horizon, start = w.start
    FROM updown_window w
    WHERE w.condition_id = c.condition_id;
    ALTER TABLE updown_checkpoint
        ALTER COLUMN asset SET NOT NULL, ALTER COLUMN horizon SET NOT NULL, ALTER COLUMN start SET NOT NULL;
    CREATE INDEX updown_checkpoint_start ON updown_checkpoint (start);
"""


class Migration(migrations.Migration):

    dependencies = [
        ("updown", "0008_window_references"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.RemoveConstraint(model_name="updowncheckpoint", name="updown_checkpoint_cid_f"),
                migrations.RenameField(model_name="updowncheckpoint", old_name="condition_id", new_name="window"),
                migrations.AlterField(
                    model_name="updowncheckpoint",
                    name="window",
                    field=models.ForeignKey(db_column="condition_id", db_index=False,
                                            on_delete=django.db.models.deletion.CASCADE,
                                            related_name="checkpoints", to="updown.updownwindow"),
                ),
                migrations.AddConstraint(
                    model_name="updowncheckpoint",
                    constraint=models.UniqueConstraint(fields=("window", "f"), name="updown_checkpoint_cid_f"),
                ),
                migrations.RemoveIndex(model_name="updowncheckpoint", name="updown_checkpoint_start"),
                migrations.RemoveField(model_name="updowncheckpoint", name="asset"),
                migrations.RemoveField(model_name="updowncheckpoint", name="horizon"),
                migrations.RemoveField(model_name="updowncheckpoint", name="start"),
            ],
            database_operations=[
                migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL),
            ],
        ),
    ]
