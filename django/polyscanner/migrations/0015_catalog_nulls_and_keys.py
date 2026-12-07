############################################################
#  [*] 0015 — the catalog says NULL when it does not know
#
#  Until now a market's unknown slug, question text,
#  description, question id, oracle and Gamma id, and an
#  event's unknown title, were stored as empty strings, so
#  "missing" looked like a value and no rule could tell the
#  two apart. This makes them NULL and adds the rules the
#  catalog always followed but never declared:
#
#    1. MarketToken: the labels lose Gamma's stray spaces
#       (1,784 of 10.9M rows on 2026-11-03), and one token
#       per (market, outcome_index) becomes a UNIQUE key —
#       its index also serves the market FK, so the plain
#       market_id index goes
#    2. Market, in ONE rewrite of the table: the empty
#       strings become NULL, the outcomes JSON goes (the
#       token labels are the same names, checked 26,367 of
#       26,367), the rewrite drops the space of the columns
#       0012 removed, CHECKs refuse a source outside gamma /
#       chain / tape and an empty string in the six text
#       columns. Before it, the indexes no query searches by
#       go — slug, question_id and gamma_id (never scanned)
#       and the pattern-ops twin of the condition_id key
#       (every lookup is an equality, which the unique key
#       serves; Django's state still lists the twin, so a
#       later AlterField of condition_id may recreate it)
#    3. Event: the untitled rows become NULL with a CHECK,
#       and the pattern-ops twins of its three unique keys
#       go (equality only there too)
#    4. MarketResolution: a CHECK on its two sources
#
#  The market rewrite holds the table's exclusive lock for
#  its whole run (14 GB → ~7 GB, ~15–20 min on production),
#  so it runs in a window with ingestion and the scheduler
#  stopped. The state half is what makemigrations generated
#  for the models; the database half is the SQL below, so
#  the six column changes cost one pass instead of six. The
#  reverse restores the columns, the empty strings, the
#  outcomes from the token labels and the indexes.
#  tests/test_migrations.py runs it both ways over data.
############################################################


import django.db.models.deletion
from django.db import migrations, models


FORWARD_SQL = """
    UPDATE polyscanner_markettoken SET outcome = btrim(outcome) WHERE outcome <> btrim(outcome);
    ALTER TABLE polyscanner_markettoken
        ADD CONSTRAINT markettoken_market_outcome_uniq UNIQUE (market_id, outcome_index);
    DROP INDEX polyscanner_markettoken_market_id_eefb0274;

    DROP INDEX polyscanner_market_condition_id_eba9b46b_like,
               polyscanner_market_slug_d08ca462, polyscanner_market_slug_d08ca462_like,
               polyscanner_market_question_id_7c87270b, polyscanner_market_question_id_7c87270b_like,
               polyscanner_market_gamma_id_7a450a63, polyscanner_market_gamma_id_7a450a63_like;
    ALTER TABLE polyscanner_market
        DROP COLUMN outcomes,
        ALTER COLUMN slug DROP NOT NULL,
        ALTER COLUMN slug TYPE varchar(255) USING nullif(slug, ''),
        ALTER COLUMN question DROP NOT NULL,
        ALTER COLUMN question TYPE text USING nullif(question, ''),
        ALTER COLUMN description DROP NOT NULL,
        ALTER COLUMN description TYPE text USING nullif(description, ''),
        ALTER COLUMN question_id DROP NOT NULL,
        ALTER COLUMN question_id TYPE varchar(66) USING nullif(question_id, ''),
        ALTER COLUMN oracle DROP NOT NULL,
        ALTER COLUMN oracle TYPE varchar(42) USING nullif(oracle, ''),
        ALTER COLUMN gamma_id DROP NOT NULL,
        ALTER COLUMN gamma_id TYPE varchar(32) USING nullif(gamma_id, ''),
        ADD CONSTRAINT market_source_valid CHECK (source IN ('gamma', 'chain', 'tape')),
        ADD CONSTRAINT market_texts_not_empty CHECK (slug <> '' AND question <> '' AND description <> ''
                                                     AND question_id <> '' AND oracle <> '' AND gamma_id <> '');

    DROP INDEX polyscanner_event_neg_risk_market_id_db876028_like, polyscanner_event_polymarket_id_fcaae526_like,
               polyscanner_event_slug_962d770f_like;
    ALTER TABLE polyscanner_event
        ALTER COLUMN title DROP NOT NULL,
        ALTER COLUMN title TYPE text USING nullif(title, ''),
        ADD CONSTRAINT event_title_not_empty CHECK (title <> '');

    ALTER TABLE polyscanner_marketresolution
        ADD CONSTRAINT marketresolution_source_valid CHECK (source IN ('chain', 'catalog'));
"""

REVERSE_SQL = """
    ALTER TABLE polyscanner_marketresolution DROP CONSTRAINT marketresolution_source_valid;

    ALTER TABLE polyscanner_event
        DROP CONSTRAINT event_title_not_empty,
        ALTER COLUMN title TYPE text USING coalesce(title, ''),
        ALTER COLUMN title SET NOT NULL;
    CREATE INDEX polyscanner_event_neg_risk_market_id_db876028_like
        ON polyscanner_event (neg_risk_market_id varchar_pattern_ops);
    CREATE INDEX polyscanner_event_polymarket_id_fcaae526_like ON polyscanner_event (polymarket_id varchar_pattern_ops);
    CREATE INDEX polyscanner_event_slug_962d770f_like ON polyscanner_event (slug varchar_pattern_ops);

    ALTER TABLE polyscanner_market
        DROP CONSTRAINT market_texts_not_empty,
        DROP CONSTRAINT market_source_valid,
        ADD COLUMN outcomes jsonb NOT NULL DEFAULT '[]'::jsonb,
        ALTER COLUMN slug TYPE varchar(255) USING coalesce(slug, ''),
        ALTER COLUMN slug SET NOT NULL,
        ALTER COLUMN question TYPE text USING coalesce(question, ''),
        ALTER COLUMN question SET NOT NULL,
        ALTER COLUMN description TYPE text USING coalesce(description, ''),
        ALTER COLUMN description SET NOT NULL,
        ALTER COLUMN question_id TYPE varchar(66) USING coalesce(question_id, ''),
        ALTER COLUMN question_id SET NOT NULL,
        ALTER COLUMN oracle TYPE varchar(42) USING coalesce(oracle, ''),
        ALTER COLUMN oracle SET NOT NULL,
        ALTER COLUMN gamma_id TYPE varchar(32) USING coalesce(gamma_id, ''),
        ALTER COLUMN gamma_id SET NOT NULL;
    ALTER TABLE polyscanner_market ALTER COLUMN outcomes DROP DEFAULT;
    UPDATE polyscanner_market m SET outcomes = t.labels
    FROM (SELECT market_id, jsonb_agg(outcome ORDER BY outcome_index) AS labels
          FROM polyscanner_markettoken GROUP BY market_id) t
    WHERE t.market_id = m.id;
    CREATE INDEX polyscanner_market_condition_id_eba9b46b_like ON polyscanner_market (condition_id varchar_pattern_ops);
    CREATE INDEX polyscanner_market_slug_d08ca462 ON polyscanner_market (slug);
    CREATE INDEX polyscanner_market_slug_d08ca462_like ON polyscanner_market (slug varchar_pattern_ops);
    CREATE INDEX polyscanner_market_question_id_7c87270b ON polyscanner_market (question_id);
    CREATE INDEX polyscanner_market_question_id_7c87270b_like ON polyscanner_market (question_id varchar_pattern_ops);
    CREATE INDEX polyscanner_market_gamma_id_7a450a63 ON polyscanner_market (gamma_id);
    CREATE INDEX polyscanner_market_gamma_id_7a450a63_like ON polyscanner_market (gamma_id varchar_pattern_ops);

    CREATE INDEX polyscanner_markettoken_market_id_eefb0274 ON polyscanner_markettoken (market_id);
    ALTER TABLE polyscanner_markettoken DROP CONSTRAINT markettoken_market_outcome_uniq;
"""


class Migration(migrations.Migration):

    dependencies = [
        ("polyscanner", "0014_tape_stub_markets"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[migrations.RunSQL(sql=FORWARD_SQL, reverse_sql=REVERSE_SQL)],
            state_operations=[
                migrations.RemoveField(
                    model_name="market",
                    name="outcomes",
                ),
                migrations.AlterField(
                    model_name="event",
                    name="title",
                    field=models.TextField(blank=True, null=True),
                ),
                migrations.AlterField(
                    model_name="market",
                    name="description",
                    field=models.TextField(blank=True, null=True),
                ),
                migrations.AlterField(
                    model_name="market",
                    name="gamma_id",
                    field=models.CharField(blank=True, max_length=32, null=True),
                ),
                migrations.AlterField(
                    model_name="market",
                    name="oracle",
                    field=models.CharField(blank=True, max_length=42, null=True),
                ),
                migrations.AlterField(
                    model_name="market",
                    name="question",
                    field=models.TextField(blank=True, null=True),
                ),
                migrations.AlterField(
                    model_name="market",
                    name="question_id",
                    field=models.CharField(blank=True, max_length=66, null=True),
                ),
                migrations.AlterField(
                    model_name="market",
                    name="slug",
                    field=models.SlugField(blank=True, db_index=False, max_length=255, null=True),
                ),
                migrations.AlterField(
                    model_name="markettoken",
                    name="market",
                    field=models.ForeignKey(db_index=False, on_delete=django.db.models.deletion.CASCADE,
                                            related_name="tokens", to="polyscanner.market"),
                ),
                migrations.AddConstraint(
                    model_name="event",
                    constraint=models.CheckConstraint(condition=models.Q(("title", ""), _negated=True),
                                                      name="event_title_not_empty"),
                ),
                migrations.AddConstraint(
                    model_name="market",
                    constraint=models.CheckConstraint(condition=models.Q(("source__in", ["gamma", "chain", "tape"])),
                                                      name="market_source_valid"),
                ),
                migrations.AddConstraint(
                    model_name="market",
                    constraint=models.CheckConstraint(
                        condition=models.Q(models.Q(("slug", ""), _negated=True),
                                           models.Q(("question", ""), _negated=True),
                                           models.Q(("description", ""), _negated=True),
                                           models.Q(("question_id", ""), _negated=True),
                                           models.Q(("oracle", ""), _negated=True),
                                           models.Q(("gamma_id", ""), _negated=True)),
                        name="market_texts_not_empty"),
                ),
                migrations.AddConstraint(
                    model_name="marketresolution",
                    constraint=models.CheckConstraint(condition=models.Q(("source__in", ["chain", "catalog"])),
                                                      name="marketresolution_source_valid"),
                ),
                migrations.AddConstraint(
                    model_name="markettoken",
                    constraint=models.UniqueConstraint(fields=("market", "outcome_index"),
                                                       name="markettoken_market_outcome_uniq"),
                ),
            ],
        ),
    ]
