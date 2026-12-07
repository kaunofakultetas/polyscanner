############################################################
#  [*] structure_v2/05_group_tape — the tape re-bucketed by
#      neg-risk set and by ladder family
#
#  Q1 and Q2 compare the legs of one GROUP at the same
#  instant: the markets of a neg-risk set (kind 'set') or
#  of a nested ladder family (kind 'fam', 04_families.py).
#  02_tape.py buckets by market, so a group's legs sit in
#  different files; this pass rewrites the tape of every
#  grouped market into group buckets (gid % 32), sorted by
#  (gid, epoch, leg), so one bucket holds whole groups.
#
#  Two steps per era: one streaming pass tags every row of
#  a grouped market and writes it into 32 raw group-bucket
#  partitions (scratch, deleted at the end), then each
#  partition is sorted into its final bucket.
#
#  Groups (cache/groups.parquet, one row per leg):
#    set — markets sharing set_key (01_markets.py) with >= 2
#          traded legs; leg = order of mkt; n_listed = all
#          dictionary rows of the set (catalog sets list
#          their untraded legs too)
#    fam — families of 04_families.py; leg = order of rank
#          (0 = loosest)
#  Markets are in at most one group (families exclude
#  neg-risk markets).
#
#  Outputs (cache/, gitignored): groups.parquet,
#  gtape_<era>/b=NN.parquet with the tape_<era> columns
#  plus gid, leg.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/structure_v2/05_group_tape.py v1
############################################################


import os
import shutil
import sys
import time

from structure_lib import CACHE, FAMILIES_PATH, MARKETS_PATH, N_BUCKETS, log, open_con, tape_dir

GROUPS_PATH = f"{CACHE}/groups.parquet"








############################################################
# gtape_dir
############################################################
#
# The group-bucketed tape folder of an era.
#
# Used by:
#   - main (below)
#   - 06_sets.py, 08_ladders.py
############################################################

def gtape_dir(era):
    return f"{CACHE}/gtape_{era}"








############################################################
# build_groups
############################################################
#
# The leg table. Sets come first (gid 0 …), families after;
# a set needs >= 2 legs that ever traded (either era).
#
# Used by:
#   - main (below)
############################################################

def build_groups(con):
    con.execute(f"""
        COPY (
            WITH s AS (
                SELECT mkt, set_key, count(*) OVER (PARTITION BY set_key) AS n_listed,
                       coalesce(maker_fills, 0) > 0 AS traded
                FROM read_parquet('{MARKETS_PATH}')
                WHERE neg_risk AND set_key IS NOT NULL AND NOT ud
            ),
            st AS (
                SELECT *, count(*) FILTER (WHERE traded) OVER (PARTITION BY set_key) AS n_traded
                FROM s
            ),
            sets AS (
                SELECT 'set' AS kind, set_key AS gkey, mkt, n_listed, n_traded,
                       (dense_rank() OVER (ORDER BY set_key) - 1)::INTEGER AS gid,
                       (row_number() OVER (PARTITION BY set_key ORDER BY mkt) - 1)::SMALLINT AS leg
                FROM st WHERE traded AND n_traded >= 2
            ),
            fams AS (
                SELECT 'fam' AS kind, fam AS gkey, mkt, count(*) OVER (PARTITION BY fam) AS n_listed,
                       count(*) OVER (PARTITION BY fam) AS n_traded,
                       ((SELECT max(gid) + 1 FROM sets) + dense_rank() OVER (ORDER BY fam) - 1)::INTEGER AS gid,
                       (row_number() OVER (PARTITION BY fam ORDER BY rank, mkt) - 1)::SMALLINT AS leg
                FROM read_parquet('{FAMILIES_PATH}')
            )
            SELECT * FROM sets UNION ALL SELECT * FROM fams
        ) TO '{GROUPS_PATH}.part' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{GROUPS_PATH}.part", GROUPS_PATH)








############################################################
# write_raw
############################################################
#
# One streaming pass over the era's tape: every row of a
# grouped market, tagged with its group and leg, written
# unsorted into 32 group-bucket partitions (scratch).
#
# Used by:
#   - main (below)
############################################################

def write_raw(con, era, raw):
    if os.path.exists(raw):
        shutil.rmtree(raw)
    con.execute(f"""
        COPY (
            SELECT g.gid, g.leg, t.*, (g.gid % {N_BUCKETS})::INTEGER AS b
            FROM read_parquet('{tape_dir(era)}/*.parquet') t
            JOIN (SELECT mkt, gid, leg FROM read_parquet('{GROUPS_PATH}')) g USING (mkt)
        ) TO '{raw}' (FORMAT parquet, PARTITION_BY (b), COMPRESSION zstd)
    """)
    open(f"{raw}/_DONE", "w").close()








############################################################
# write_bucket
############################################################
#
# One raw partition → its final bucket, sorted by (gid,
# epoch, leg) so a reader can walk whole groups in order.
#
# Used by:
#   - main (below)
############################################################

def write_bucket(con, era, raw, k):
    out = f"{gtape_dir(era)}/b={k:02d}.parquet"
    if os.path.exists(out):
        return
    if not os.path.isdir(f"{raw}/b={k}"):
        con.execute(f"COPY (SELECT * EXCLUDE (b) FROM read_parquet('{raw}/b=0/*.parquet') LIMIT 0) TO '{out}' (FORMAT parquet)")
        return
    con.execute(f"""
        COPY (
            SELECT * EXCLUDE (b) FROM read_parquet('{raw}/b={k}/*.parquet')
            ORDER BY gid, epoch, leg
        ) TO '{out}.part' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{out}.part", out)








############################################################
# main
############################################################
#
# Groups (rebuilt every run: cheap, and 04_families.py may
# have changed), then the era's group buckets.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    era = sys.argv[1]
    con = open_con()
    t = time.time()
    if not os.path.exists(GROUPS_PATH) or "--regroup" in sys.argv:
        if os.path.exists(gtape_dir(era)):
            shutil.rmtree(gtape_dir(era))
        build_groups(con)
    n = con.execute(f"SELECT kind, count(*), count(DISTINCT gid) FROM read_parquet('{GROUPS_PATH}') GROUP BY 1").fetchall()
    log(f"groups: {n}")
    os.makedirs(gtape_dir(era), exist_ok=True)
    raw = f"{CACHE}/graw_{era}"
    done = all(os.path.exists(f"{gtape_dir(era)}/b={k:02d}.parquet") for k in range(N_BUCKETS))
    if not done and not os.path.exists(f"{raw}/_DONE"):
        write_raw(con, era, raw)
        log(f"{era}: raw group rows written ({time.time() - t:.0f}s)")
    for k in range(N_BUCKETS):
        write_bucket(con, era, raw, k)
    if os.path.exists(raw):
        shutil.rmtree(raw)
    rows = con.execute(f"SELECT count(*) FROM read_parquet('{gtape_dir(era)}/*.parquet')").fetchone()[0]
    log(f"{era}: {rows:,} group-tape rows ({time.time() - t:.0f}s)")








if __name__ == "__main__":
    main()
