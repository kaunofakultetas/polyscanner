#!/bin/sh
############################################################
#  [*] 01_truth — ground truth and chain facts from Postgres
#
#  First step of the updown_identify study. Two read-only
#  exports from the production catalog (psql inside the
#  postgres container, 120 s statement timeout, no writes):
#
#    cache/catalog.csv — catalog (source='gamma') crypto
#        up/down markets of the crypto resolver's families
#        (<a>-updown-<5m|15m|4h>-<epoch>) with the chain
#        facts discovery merged in (question_id, oracle,
#        created_block) and their resolution. Found through
#        the slug btree's LIKE-prefix index (21 prefixes);
#        rows without created_block (created before the
#        discovery backfill's first block, 85,350,000) are
#        kept — 02_targets.py drops them.
#    cache/chain.csv   — every source='chain' market of the
#        crypto resolver (no slug, no text), with resolution.
#        Chain rows were all inserted after the catalog seed,
#        so `id >= CHAIN_MIN_ID` is a pkey range scan instead
#        of a scan of the 4 GB heap.
#
#  Hourly / daily "Up or Down" markets are NOT here: they go
#  through the UMA adapter and carry their question text on
#  chain (see FINDINGS).
#
#    sh research/updown_identify/01_truth.sh
############################################################

set -e
cd "$(dirname "$0")/../.."

OUT=research/updown_identify/cache
ORACLE=0x58e1745bedda7312c4cddb72618923da1b90efde

# first id of a source='chain' row (the catalog seed ends at
# 1,018,887; probed 2026-09-28)
CHAIN_MIN_ID=1018888

mkdir -p "$OUT"

# -q keeps the SET acknowledgements out of the CSV; no
# parallel workers — their shared memory overflows the
# container's 64 MB /dev/shm ("could not resize shared
# memory segment")
psql_csv() {
    sudo -n docker exec -i polyscanner-postgres psql -U polyscanner -q -v ON_ERROR_STOP=1 -At \
        -c "SET statement_timeout='120s'" -c "SET max_parallel_workers_per_gather = 0" -c "$1"
}


# STEP 1: the catalog rows of the 7 assets × 3 slug families
# ==========================================================
PREFIXES=""
for a in btc eth sol xrp doge bnb hype; do
    for h in 5m 15m 4h; do
        PREFIXES="$PREFIXES OR m.slug LIKE '$a-updown-$h-%'"
    done
done
PREFIXES="${PREFIXES# OR }"

psql_csv "COPY (
    SELECT m.condition_id, m.slug, m.question_id, m.oracle, m.created_block, m.source,
           r.winning_index, r.resolved_block, extract(epoch FROM r.resolved_at)::bigint AS resolved_epoch,
           r.source AS resolution_source
    FROM polyscanner_market m
    LEFT JOIN polyscanner_marketresolution r ON r.market_id = m.id
    WHERE ($PREFIXES)
) TO STDOUT WITH CSV HEADER" > "$OUT/catalog.csv.part"
mv "$OUT/catalog.csv.part" "$OUT/catalog.csv"
echo "catalog rows: $(($(wc -l < "$OUT/catalog.csv") - 1))"


# STEP 2: the chain-only markets of the crypto resolver
# =====================================================
psql_csv "COPY (
    SELECT m.condition_id, m.question_id, m.created_block, m.closed,
           r.winning_index, r.resolved_block, extract(epoch FROM r.resolved_at)::bigint AS resolved_epoch
    FROM polyscanner_market m
    LEFT JOIN polyscanner_marketresolution r ON r.market_id = m.id
    WHERE m.id >= $CHAIN_MIN_ID AND m.source = 'chain' AND m.oracle = '$ORACLE'
) TO STDOUT WITH CSV HEADER" > "$OUT/chain.csv.part"
mv "$OUT/chain.csv.part" "$OUT/chain.csv"
echo "chain rows: $(($(wc -l < "$OUT/chain.csv") - 1))"
