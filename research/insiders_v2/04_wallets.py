############################################################
#  [*] 04_wallets — wallet history and informedness ledgers
#
#  Point-in-time wallet facts for the signal features
#  (05_probes.py). Two runs, so the 5.5 GB V1 tape can go
#  before the V2 era is built (the study's disk cap):
#
#    v1 — while the full V1 tape exists: the V1 ledger
#         observations, and the RESIDUE tape (tape_v1r:
#         every V1 fill of the markets still trading within
#         TAIL_S of the switch — all the V1 history the V2
#         run needs)
#    v2 — after 02_tape.py v2: the V2 observations, the
#         wallet tables of both eras and the merged ledger
#
#  Outputs:
#
#    cache/firsts_<era>, wagg_<era>.parquet — each era's
#        entries condensed (the entries files of 02_tape.py
#        are scratch after this)
#    cache/wallets.parquet — wid, first fill anywhere (all
#        markets, up/down included), markets entered, fills
#        and USD (lifetime: descriptive only, never a rule
#        input)
#    cache/wallet_firsts.parquet — each wallet's first
#        FIRSTS_K market entries; "prior markets" of a
#        signal = entries before the wallet's first fill in
#        the signal's market (the traders study's rank)
#    cache/obs_<era>/b<k>.parquet — ledger observations, one
#        row per (wallet, kind, observation):
#          'res' — a resolved market's taker return per $
#                  (gross: Σcash + payoff1·Σtok1 over the
#                  wallet's taker fills / their USD — the
#                  traders study's "resk" basis), known when
#                  the market's outcome was public (below)
#          'mo'  — a (market, ISO week) +1h taker markout
#                  per $ (price 1h after each taker fill
#                  minus its own price, long1-signed), known
#                  1h after the group's last fill
#          'lsw' — a won longshot: the wallet's taker buys
#                  of the winning token at VWAP ≤ 20c for ≥
#                  $1k, known when the outcome was
#        Each market's 'res' / 'lsw' are computed ONCE with
#        all its taker legs: in the v1 run for markets that
#        stopped trading before the residue window, in the
#        v2 run for the residue and V2 markets; 'mo' groups
#        are per era (a week that straddles the switch is
#        two groups)
#    cache/ledger/s=<k>.parquet (k = wid % N_SLICES) — the
#        observations in known-time order with running sums
#        cum_n / cum_s / cum_ss / cum_fills per (wallet,
#        kind), up to and including the row
#
#  Known time of an outcome: the chain resolution time;
#  before the production pipeline (~2026-03) the last maker
#  fill if its price was decisive (≤ 5c / ≥ 95c), else the
#  later of the last fill and the scheduled end — plus one
#  hour either way.
#
#    python3 /research/insiders_v2/04_wallets.py v1|v2
############################################################


import os
import shutil
import sys

from insiders_common import (
    study_connect, log, save, buckets, tape_path, CACHE, MARKETS_PATH, WALLETS_PATH, FIRSTS_PATH, TAPE_DIR,
    CUTOVER_EPOCH, RESIDUE_DIR, TAIL_S,
)

ENTRIES = {"v1": f"{CACHE}/entries_v1.parquet", "v2": f"{CACHE}/entries_v2.parquet"}
OBS_DIR = {"v1": f"{CACHE}/obs_v1", "v2": f"{CACHE}/obs_v2"}
LEDGER_DIR = f"{CACHE}/ledger"

# first market entries kept per wallet (prior markets are
# only needed up to "more than a fresh wallet has")
FIRSTS_K = 12

# the ledger is split by wid % N_SLICES so each slice sorts
# inside the memory budget
N_SLICES = 8

# a won longshot (kind 'lsw')
LSW_Q = 0.2
LSW_STAKE = 1000

# the residue: markets whose last fill (either era) is at
# most TAIL_S before the switch
RESIDUE_SQL = f"last_epoch >= {CUTOVER_EPOCH - TAIL_S}"








############################################################
# condense_era
############################################################
#
# One era's entries (02_tape.py) condensed to what the
# wallet tables need — each wallet's first FIRSTS_K market
# entries (firsts_<era>) and its per-era totals (wagg_<era>)
# — and deletes the multi-GB entries file. Kept if already
# built.
#
# Used by:
#   - main (below)
############################################################

def condense_era(con, era):
    firsts, wagg = f"{CACHE}/firsts_{era}.parquet", f"{CACHE}/wagg_{era}.parquet"
    if os.path.exists(firsts) and os.path.exists(wagg):
        return
    con.execute(f"""
        COPY (
            SELECT wid, x.mid, x.first_epoch
            FROM (SELECT wid, unnest(min_by({{'mid': mid, 'first_epoch': first_epoch}}, first_epoch, {FIRSTS_K})) AS x
                  FROM read_parquet('{ENTRIES[era]}')
                  GROUP BY wid)
        ) TO '{firsts}' (FORMAT parquet, COMPRESSION zstd)
    """)
    con.execute(f"""
        COPY (
            SELECT wid, min(first_epoch) AS first_epoch, count(*) AS n_markets, sum(n) AS n_fills, sum(usd) AS usd
            FROM read_parquet('{ENTRIES[era]}') GROUP BY wid
        ) TO '{wagg}' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.remove(ENTRIES[era])








############################################################
# write_wallets
############################################################
#
# wallets.parquet and wallet_firsts.parquet from the
# condensed eras. The first FIRSTS_K entries overall are
# among the union of each era's first FIRSTS_K (top-k
# merge); a market entered in both eras counts once, at its
# earlier entry.
#
# Used by:
#   - main (below)
############################################################

def write_wallets(con, era_list):
    firsts = [f"{CACHE}/firsts_{era}.parquet" for era in era_list]
    con.execute(f"""
        COPY (
            SELECT wid, mid, first_epoch, (row_number() OVER (PARTITION BY wid ORDER BY first_epoch, mid) - 1)::INTEGER AS k
            FROM (SELECT wid, mid, min(first_epoch) AS first_epoch FROM read_parquet({firsts}) GROUP BY wid, mid)
            QUALIFY k < {FIRSTS_K}
        ) TO '{FIRSTS_PATH}' (FORMAT parquet, COMPRESSION zstd)
    """)
    aggs = " UNION ALL ".join(f"SELECT *, '{era}' AS era FROM read_parquet('{CACHE}/wagg_{era}.parquet')"
                              for era in era_list)
    con.execute(f"""
        COPY (
            SELECT wid, min(first_epoch)::INTEGER AS first_epoch,
                   sum(n_markets)::INTEGER AS n_markets_eras, sum(n_fills)::BIGINT AS n_fills, sum(usd) AS usd,
                   coalesce(sum(n_markets) FILTER (WHERE era = 'v1'), 0)::INTEGER AS n_markets_v1,
                   coalesce(sum(n_markets) FILTER (WHERE era = 'v2'), 0)::INTEGER AS n_markets_v2,
                   min(first_epoch) FILTER (WHERE era = 'v2')::INTEGER AS first_epoch_v2
            FROM ({aggs}) GROUP BY wid
        ) TO '{WALLETS_PATH}' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# load_bucket
############################################################
#
# One market bucket into temp table t with p1, the long1
# sign l1 and `own` = the fill belongs to the run's era: v1
# = the full V1 tape; v2 = the V2 tape plus the residue of
# V1 (own = false there).
#
# Used by:
#   - main (below)
############################################################

def load_bucket(con, run, bucket):
    if run == "v1":
        src = f"SELECT *, true AS own FROM read_parquet('{tape_path('v1', bucket)}')"
    else:
        src = (f"SELECT *, true AS own FROM read_parquet('{tape_path('v2', bucket)}') UNION ALL "
               f"SELECT *, false AS own FROM read_parquet('{RESIDUE_DIR}/b={bucket}/*.parquet')")
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE t AS
        SELECT mid, wid, epoch, block, li, flags, usd, tok, price, p1(flags, price) AS p1, long1(flags) AS l1, own
        FROM ({src})
    """)








############################################################
# write_known
############################################################
#
# The outcome-known time (header rule) of the loaded
# bucket's markets into temp table kn, with `residue` (the
# market traded within TAIL_S of the switch).
#
# Used by:
#   - main (below)
############################################################

def write_known(con):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE kn AS
        WITH last AS (
            SELECT mid, max(epoch) AS last_fill, arg_max(p1, (epoch, block, li)) AS last_p1
            FROM t WHERE is_maker(flags) GROUP BY mid
        )
        SELECT m.mid, m.payoff1, m.{RESIDUE_SQL} AS residue,
               CASE WHEN m.res_epoch IS NOT NULL THEN m.res_epoch
                    WHEN last.last_p1 <= 0.05 OR last.last_p1 >= 0.95 THEN last.last_fill
                    ELSE greatest(last.last_fill, coalesce(m.end_epoch, 0)) END + 3600 AS known
        FROM last JOIN read_parquet('{MARKETS_PATH}') m USING (mid)
    """)








############################################################
# write_observations
############################################################
#
# The loaded bucket's ledger observations (header kinds and
# split by run) → obs_<run>/b<bucket>.parquet. The +1h price
# of a taker fill is the last maker fill at or before t +
# 1h; when the market's outcome was public by then, its
# payoff. 'mo' uses the run's own fills only.
#
# Used by:
#   - main (below)
############################################################

def write_observations(con, run, bucket):
    res_markets = "NOT kn.residue" if run == "v1" else "TRUE"
    con.execute(f"""
        COPY (
            WITH tk AS (
                SELECT * FROM t WHERE NOT is_maker(flags) AND usd > 0
            ),
            res AS (
                SELECT tk.wid, 'res' AS kind, kn.known,
                       (sum(CASE WHEN is_tok1(tk.flags) THEN CASE WHEN is_buy(tk.flags) THEN -tk.usd ELSE tk.usd END
                                 ELSE CASE WHEN is_buy(tk.flags) THEN tk.tok - tk.usd ELSE tk.usd - tk.tok END END)
                        + any_value(kn.payoff1) * sum(tk.l1 * tk.tok)) / sum(tk.usd) AS v,
                       count(*)::INTEGER AS fills
                FROM tk JOIN kn USING (mid)
                WHERE kn.payoff1 IS NOT NULL AND {res_markets}
                GROUP BY tk.wid, tk.mid, kn.known
            ),
            lsw AS (
                SELECT tk.wid, 'lsw' AS kind, kn.known, 1.0 AS v, count(*)::INTEGER AS fills
                FROM tk JOIN kn USING (mid)
                WHERE is_buy(tk.flags) AND kn.payoff1 IN (0.0, 1.0) AND {res_markets}
                  AND (CASE WHEN is_tok1(tk.flags) THEN kn.payoff1 ELSE 1 - kn.payoff1 END) = 1
                GROUP BY tk.wid, tk.mid, is_tok1(tk.flags), kn.known
                HAVING sum(tk.usd) >= {LSW_STAKE} AND sum(tk.usd) <= {LSW_Q} * sum(tk.tok)
            ),
            mk AS (
                SELECT mid, epoch, block, li, p1 FROM t WHERE is_maker(flags)
            ),
            h AS (
                SELECT tk.wid, tk.mid, tk.epoch, tk.usd, tk.tok, tk.l1, tk.p1,
                       CASE WHEN kn.known <= tk.epoch + 3600 AND kn.payoff1 IS NOT NULL THEN kn.payoff1
                            ELSE mk.p1 END AS p1h
                FROM tk
                JOIN kn USING (mid)
                ASOF JOIN mk ON mk.mid = tk.mid AND mk.epoch <= tk.epoch + 3600
                WHERE tk.own
            ),
            mo AS (
                SELECT wid, 'mo' AS kind, max(epoch) + 3600 AS known, sum(l1 * (p1h - p1) * tok) / sum(usd) AS v,
                       count(*)::INTEGER AS fills
                FROM h
                GROUP BY wid, mid, date_trunc('week', to_timestamp(epoch))
            )
            SELECT wid, kind, known::BIGINT AS known, v::DOUBLE AS v, fills FROM res
            UNION ALL SELECT wid, kind, known::BIGINT, v, fills FROM lsw
            UNION ALL SELECT wid, kind, known::BIGINT, v, fills FROM mo
        ) TO '{OBS_DIR[run]}/b{bucket:02d}.parquet' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# write_residue
############################################################
#
# The loaded V1 bucket's fills of residue markets →
# tape_v1r/b=<bucket>/ (same layout as the compact tape).
#
# Used by:
#   - main (below)
############################################################

def write_residue(con, bucket):
    out = f"{RESIDUE_DIR}/b={bucket}"
    os.makedirs(out, exist_ok=True)
    con.execute(f"""
        COPY (
            SELECT t.mid, t.wid, t.epoch, t.block, t.li, t.flags, t.usd, t.tok, t.price, 0::FLOAT AS fee,
                   NULL::UBIGINT AS cwid
            FROM t JOIN kn USING (mid)
            WHERE kn.residue
        ) TO '{out}/data_0.parquet' (FORMAT parquet, COMPRESSION zstd)
    """)








############################################################
# write_ledger
############################################################
#
# Running sums per (wallet, kind) in known-time order over
# the observations of the given runs, one wallet slice at a
# time → ledger/s=<k>.parquet.
#
# Used by:
#   - main (below)
############################################################

def write_ledger(con, runs):
    if os.path.isdir(LEDGER_DIR):
        shutil.rmtree(LEDGER_DIR)
    os.makedirs(LEDGER_DIR)
    files = [f"{OBS_DIR[r]}/b*.parquet" for r in runs]
    for k in range(N_SLICES):
        con.execute(f"""
            COPY (
                SELECT wid, kind, known,
                       count(*) OVER w AS cum_n, sum(v) OVER w AS cum_s, sum(v * v) OVER w AS cum_ss,
                       sum(fills) OVER w AS cum_fills
                FROM read_parquet({files})
                WHERE wid % {N_SLICES} = {k}
                WINDOW w AS (PARTITION BY wid, kind ORDER BY known, v ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
            ) TO '{LEDGER_DIR}/s={k}.parquet' (FORMAT parquet, COMPRESSION zstd)
        """)
        log(f"ledger slice {k} written")








############################################################
# main
############################################################
#
# v1: wallet tables (V1) → per bucket: known times, V1
# observations, residue tape → the V1 ledger. v2: wallet
# tables (both eras) → per bucket: V2 + residue
# observations → the merged ledger. Then a coverage summary.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    run = sys.argv[1]
    con = study_connect()
    era_list = ["v1"] if run == "v1" else ["v1", "v2"]


    # STEP 1: first-seen and first entries of every wallet
    # ====================================================
    for era in era_list:
        condense_era(con, era)
    write_wallets(con, era_list)
    n = con.execute(f"SELECT count(*), count(*) FILTER (WHERE first_epoch >= {CUTOVER_EPOCH}) "
                    f"FROM read_parquet('{WALLETS_PATH}')").fetchone()
    log(f"wallets: {n[0]:,} ({n[1]:,} first seen in the V2 era)")


    # STEP 2: per bucket — known times, observations, and (v1)
    # the residue tape
    # ========================================================
    if os.path.isdir(OBS_DIR[run]):
        shutil.rmtree(OBS_DIR[run])
    os.makedirs(OBS_DIR[run])
    if run == "v1" and os.path.isdir(RESIDUE_DIR):
        shutil.rmtree(RESIDUE_DIR)
    for b in buckets():
        load_bucket(con, run, b)
        write_known(con)
        write_observations(con, run, b)
        if run == "v1":
            write_residue(con, b)
        log(f"bucket {b}: done")


    # STEP 3: the running-sum ledger, slice by slice (the V2
    # observations are scratch once it is built; the V1 ones
    # are kept — a V2 rerun needs them and tape_v1 is gone)
    # ======================================================
    write_ledger(con, ["v1"] if run == "v1" else ["v1", "v2"])
    if run == "v2":
        shutil.rmtree(OBS_DIR["v2"])
    summary = con.execute(f"""
        SELECT kind, count(*) AS rows, count(DISTINCT wid) AS wallets,
               count(DISTINCT wid) FILTER (WHERE cum_n >= 5 AND cum_fills >= 20) AS scorable,
               count(*) FILTER (WHERE known >= {CUTOVER_EPOCH}) AS rows_after_switch
        FROM read_parquet('{LEDGER_DIR}/*.parquet') GROUP BY kind ORDER BY kind
    """).df()
    save(summary, f"ledger_summary_{run}")








if __name__ == "__main__":
    main()
