############################################################
#  [*] 0020 — the compact trades hypertable, beside the old
#
#  The trades hypertable held 161 GB in November 2026, and
#  most of it was text and floats: the transaction hash as
#  64 hex characters, the signer and the counterparty as
#  42-character addresses, the amounts as doubles. This
#  creates the same table in a compact layout, empty, under
#  the name trades_compact:
#
#    tx                bytea — the hash's 32 bytes
#    wallet_id,        polyscanner_wallet ids — the signer
#    counterparty_id   and the event's taker
#    usd_micro,        the amounts as integer micro-units
#    token_micro,      (USDC and the outcome tokens have 6
#    fee_micro         decimals; the tape's cents fit too)
#
#  price stays a stored double: the tape rounded its prices
#  on their own, so they cannot be recomputed from the
#  amounts. tx_hash, usd_amount, token_amount and fee are
#  VIRTUAL columns over the stored ones — nothing on disk,
#  and the values the old columns held (the hash without the
#  0x some tape rows kept), so every reader that selects or
#  filters by those names works unchanged. Measured on two
#  production weeks (one tape, one chain), compressed: 43%
#  smaller, every row read back identical.
#
#  The columnstore layout is the old one's (no segmentby,
#  ordered by market then time), with the bloom filter on
#  wallet_id in place of address, and a second one on
#  token_id: the repair of late attributions patches a
#  compressed week one token at a time (analytics/repair.py),
#  and the filter leaves it the few batches holding that
#  token — 0.85 s a token on a production week where the
#  scan of every batch took 24 s — for half a megabyte a
#  week. So are the 7-day chunks, on the same boundaries, and
#  the two partial indexes.
#  The rows come later and online: the compact_trades
#  command (in the tree until 0021's deploy) copies the
#  history chunk by chunk and keeps it current, and 0021
#  swaps the two tables' names.
############################################################


from django.db import migrations


BUILD_SQL = """
    CREATE TABLE trades_compact (
        time            timestamptz NOT NULL,
        block_number    bigint NOT NULL,
        tx              bytea NOT NULL,
        log_index       integer NOT NULL,
        wallet_id       bigint NOT NULL,
        role            text NOT NULL,
        direction       text NOT NULL,
        usd_micro       bigint,
        token_micro     bigint,
        price           double precision,
        condition_id    text,
        nonusdc_side    text,
        token_id        numeric(78, 0),
        counterparty_id bigint,
        fee_micro       bigint,
        exchange        smallint,
        source          smallint,
        tx_hash         text GENERATED ALWAYS AS (encode(tx, 'hex')) VIRTUAL,
        usd_amount      double precision GENERATED ALWAYS AS (usd_micro / 1e6::double precision) VIRTUAL,
        token_amount    double precision GENERATED ALWAYS AS (token_micro / 1e6::double precision) VIRTUAL,
        fee             double precision GENERATED ALWAYS AS (fee_micro / 1e6::double precision) VIRTUAL
    );
    SELECT create_hypertable('trades_compact', 'time', chunk_time_interval => INTERVAL '7 days');
    ALTER TABLE trades_compact SET (
        timescaledb.compress,
        timescaledb.compress_segmentby = '',
        timescaledb.compress_orderby = 'condition_id, time',
        timescaledb.compress_index = 'bloom(wallet_id), bloom(token_id)'
    );
    CREATE INDEX trades_compact_condition_time_idx ON trades_compact (condition_id, time DESC)
        WHERE condition_id IS NOT NULL;
    CREATE INDEX trades_compact_unattributed_idx ON trades_compact (token_id) WHERE condition_id IS NULL;
"""








class Migration(migrations.Migration):

    dependencies = [
        ("polyscanner", "0019_trades_unattributed_index"),
    ]

    operations = [
        migrations.RunSQL(sql=BUILD_SQL, reverse_sql="DROP TABLE trades_compact;"),
    ]
