############################################################
#  [*] 0011 — every neg-risk group becomes an Event
#
#  Until now the catalog kept event information in two
#  places: polyscanner_event for the Gamma events of the
#  markets.parquet seed, and — for the neg-risk questions
#  discovery finds on chain — a copy of the group's title
#  and Gamma event id in raw_data.neg_risk_event of every
#  question, with the group id itself on each market
#  (neg_risk_market_id). This moves the groups into the one
#  table, keyed by the new Event.neg_risk_market_id, and
#  points every market of a group at its event:
#
#    1. a Gamma event whose markets carry a group id becomes
#       that group's event (one group per event and one
#       event per group in the data, checked 2026-10-27)
#    2. a group whose MarketPrepared names the Gamma event id
#       of a still group-less event joins that event
#    3. every other group gets an event of its own: titled
#       from its MarketPrepared where discovery saw one,
#       untitled where the group was prepared before the
#       scanned range; a Gamma event id another event holds
#       already stays off (polymarket_id is unique)
#    4. every market of a group that has no event yet points
#       at its group's event
#    5. and, separately, a resolved market is closed: Gamma
#       rows kept the catalog's flag even after the chain
#       resolved them
#
#  The groups are read once into a temp table — the market
#  heap is large and every step needs them. All of it is
#  plain row work (readers are never blocked); the columns
#  it reads are dropped by 0012, once the data is moved —
#  until then the new events must fill the old NOT NULL
#  columns too (with the values 0012 throws away).
#  tests/test_migrations.py runs it over a little of every
#  case the data holds. One-way: the reverse only drops the
#  new column again.
############################################################


from django.db import migrations, models


GROUP_EVENTS_SQL = """
    CREATE TEMP TABLE nr_groups ON COMMIT DROP AS
    SELECT id, event_id, neg_risk_market_id AS grp,
           raw_data -> 'neg_risk_event' ->> 'title' AS title,
           nullif(raw_data -> 'neg_risk_event' ->> 'gamma_event_id', '') AS gid,
           raw_data ? 'neg_risk_event' AS has_info
    FROM polyscanner_market
    WHERE neg_risk_market_id <> '';
    CREATE INDEX ON nr_groups (grp);
    ANALYZE nr_groups;

    UPDATE polyscanner_event e SET neg_risk_market_id = g.grp, updated_at = now()
    FROM (
        SELECT DISTINCT ON (grp) grp, event_id FROM nr_groups
        WHERE event_id IS NOT NULL
        ORDER BY grp, event_id
    ) g
    WHERE e.id = g.event_id AND e.neg_risk_market_id IS NULL;

    UPDATE polyscanner_event e SET
        neg_risk_market_id = g.grp,
        title = CASE WHEN e.title = '' THEN coalesce(g.title, '') ELSE e.title END,
        updated_at = now()
    FROM (
        SELECT DISTINCT ON (gid) grp, title, gid
        FROM (SELECT DISTINCT ON (grp) grp, title, gid FROM nr_groups WHERE has_info ORDER BY grp) i
        WHERE gid IS NOT NULL
        ORDER BY gid, grp
    ) g
    WHERE e.polymarket_id = g.gid
      AND e.neg_risk_market_id IS NULL
      AND NOT EXISTS (SELECT 1 FROM polyscanner_event x WHERE x.neg_risk_market_id = g.grp);

    INSERT INTO polyscanner_event (polymarket_id, neg_risk_market_id, slug, title, description, category,
                                   active, closed, volume, liquidity, neg_risk, raw_data, created_at, updated_at)
    SELECT CASE WHEN g.first_claim AND NOT EXISTS (SELECT 1 FROM polyscanner_event x WHERE x.polymarket_id = g.gid)
                THEN g.gid END,
           g.grp, NULL, coalesce(g.title, ''), '', '', true, false, 0, 0, true, '{}'::jsonb, now(), now()
    FROM (
        SELECT grp, title, gid, row_number() OVER (PARTITION BY gid ORDER BY grp) = 1 AS first_claim
        FROM (SELECT DISTINCT ON (grp) grp, title, gid FROM nr_groups ORDER BY grp, has_info DESC) d
    ) g
    WHERE NOT EXISTS (SELECT 1 FROM polyscanner_event x WHERE x.neg_risk_market_id = g.grp);

    UPDATE polyscanner_market m SET event_id = e.id, updated_at = now()
    FROM nr_groups n
    JOIN polyscanner_event e ON e.neg_risk_market_id = n.grp
    WHERE m.id = n.id AND n.event_id IS NULL;

    UPDATE polyscanner_market m SET closed = true, updated_at = now()
    FROM polyscanner_marketresolution r
    WHERE r.market_id = m.id AND NOT m.closed;
"""


class Migration(migrations.Migration):

    dependencies = [
        ("polyscanner", "0010_trades_columnstore_layout"),
    ]

    operations = [
        migrations.AlterModelOptions(name="event", options={}),
        migrations.AlterModelOptions(name="market", options={}),
        migrations.AddField(
            model_name="event",
            name="neg_risk_market_id",
            field=models.CharField(blank=True, max_length=66, null=True, unique=True),
        ),
        migrations.AlterField(
            model_name="event",
            name="polymarket_id",
            field=models.CharField(blank=True, max_length=255, null=True, unique=True),
        ),
        migrations.AlterField(
            model_name="event",
            name="slug",
            field=models.SlugField(blank=True, max_length=255, null=True, unique=True),
        ),
        migrations.AlterField(
            model_name="event",
            name="title",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.RunSQL(sql=GROUP_EVENTS_SQL, reverse_sql=migrations.RunSQL.noop),
    ]
