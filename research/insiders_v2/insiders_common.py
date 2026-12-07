############################################################
#  [*] insiders_v2/insiders_common — shared helpers
#
#  "Is there insider-like flow in Polymarket that can be
#  detected IN ADVANCE from public chain data and FOLLOWED
#  profitably after fees and a realistic delay?" Paths, the
#  period split, the compact tape encoding, the fee model
#  and the follow-return statistics every script needs.
#
#  Pipeline (each stage reads the caches of the previous):
#
#    01_markets.py  — study market table: int ids, payoff,
#                     category, event cluster, ex-ante
#                     scheduled end (catalog or question)
#    02_tape.py v1|v2 — the ONE pass per era over the tape:
#                     every fill of the non-updown markets,
#                     compact and bucketed by market; plus
#                     per-(wallet, market) entries of ALL
#                     markets (wallet history)
#    03_fees.py     — the V2 taker fee schedule, measured
#    04_wallets.py v1|v2 — wallet first-seen, first entries,
#                     the point-in-time informedness ledger
#                     (v1 also writes the V1 residue tape,
#                     so the full V1 tape can be pruned)
#    05_probes.py v1|v2 — candidate signal fills with their
#                     ex-ante features and the follow entry
#                     at +30 s / +2 min / +10 min
#    06_design.py   — the variant scan on design (V1) and
#                     validation (V2 to 2026-06-30), with
#                     capacity for the winners
#    07_test.py     — the ONE pre-registered test run
#    08_cases.py    — descriptive case studies
#    09_test_breakdown.py — descriptive splits of the test
#                     bets
#
#  Periods (signal time t):
#
#    design      the V1 tape (t < CUTOVER_EPOCH), no fees
#                on the tape → the V2-measured schedule
#    validation  V2, CUTOVER_EPOCH <= t < DESIGN_END
#    test        V2, DESIGN_END <= t < TEST_END, markets
#                resolved by RES_EDGE — touched once
#
#  The compact tape (cache/tape_<era>/b=<k>/*.parquet, k =
#  mid % N_BUCKETS): mid (study market id), wid (64-bit
#  hash of the wallet address — no dictionary needed;
#  addresses_v1.parquet maps V1 wallets back), epoch,
#  block, li (log index), flags, usd, tok, price (the
#  traded token's), fee (V2 only, USD) and cwid (V2 maker
#  rows: the TAKER wallet of the match). `flags` packs the
#  string columns:
#
#    bit 0 (1) — role = 'maker'
#    bit 1 (2) — direction = 'BUY'
#    bit 2 (4) — side = 'token1'
#
#  Event clustering (CIs and the "distinct events" count):
#  the catalog event, else the neg-risk market (one
#  neg-risk event = one winner), else — chain-discovered
#  binary markets carry no event — category × resolution
#  hour (the markets of one game resolve together). The
#  coarser category × resolution day is the robustness
#  check.
############################################################


import os
import sys

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

sys.path.insert(0, "/research/common")
from research_common import connect, CUTOVER_EPOCH, CUTOVER_BLOCK, WALLET_MARKET_PATH  # noqa: E402,F401

STUDY = "/research/insiders_v2"

# INS_CACHE / INS_RESULTS / INS_BUCKETS: smoke-test mode —
# a separate cache and results folder, and a bucket subset
# ("0,1") for the per-bucket stages
CACHE = os.environ.get("INS_CACHE", f"{STUDY}/cache")
RESULTS = os.environ.get("INS_RESULTS", f"{STUDY}/results")
ONLY_BUCKETS = os.environ.get("INS_BUCKETS")
TMP = f"{CACHE}/tmp"

# hard cap on DuckDB's spill (the host disk is shared with
# the production database and four other studies)
MAX_SPILL = os.environ.get("INS_MAX_SPILL", "4GB")

MARKETS_PATH = f"{CACHE}/markets.parquet"
WALLETS_PATH = f"{CACHE}/wallets.parquet"
FIRSTS_PATH = f"{CACHE}/wallet_firsts.parquet"
LEDGER_PATH = f"{CACHE}/ledger.parquet"
FEES_PATH = f"{CACHE}/fees.parquet"
TAPE_DIR = {"v1": f"{CACHE}/tape_v1", "v2": f"{CACHE}/tape_v2"}
ENTRIES_DIR = {"v1": f"{CACHE}/entries_v1", "v2": f"{CACHE}/entries_v2"}
TAKER_DIR = f"{CACHE}/taker"
PROBES_DIR = {"v1": f"{CACHE}/probes_v1", "v2": f"{CACHE}/probes_v2"}

# the V1 RESIDUE tape (04_wallets.py v1): every V1 fill of
# the markets still trading within TAIL_S of the switch —
# all the V1 history the V2 runs need once tape_v1 is gone
RESIDUE_DIR = f"{CACHE}/tape_v1r"
TAIL_S = 2 * 86400

# markets are spread over this many tape buckets (mid % N)
N_BUCKETS = 32

# Periods (UTC epochs)
DESIGN_END = 1782864000   # 2026-07-01 00:00 — validation ends, test starts
TEST_END = 1790812800     # 2026-10-01 00:00 — last test signal before this
RES_EDGE = 1791648000     # 2026-10-10 16:00 — the markets_v2 export

# the flag bits of the compact tape
F_MAKER, F_BUY, F_TOK1 = 1, 2, 4

# category groups (production categories); crypto up/down
# is outside this study — its "information" is the Binance
# price, studied as a latency race in research/crypto_updown
UPDOWN = "crypto_updown"
CATEGORIES = ["sports", "politics", "culture", "economics", "crypto_other", "weather", "other"]

# Follow trade: we see a fill on chain ~10–15 s after it
# happens; the entry window starts DELAYS seconds after the
# signal fill and lasts ENTRY_WINDOW seconds; capacity = buy
# side USD at most CAP_SLIP above the entry in that window
DELAYS = [30, 120, 600]
ENTRY_WINDOW = 600
CAP_SLIP = 0.02

# fee assumed where the measured schedule has no cell (the
# research brief's conservative flat taker cost)
FEE_FALLBACK = 0.02

# esports questions start with the game's name (add_subcat)
ESPORTS_RE = (r"^(?:counter-strike|cs2|cs:go|dota 2|lol:|league of legends|valorant|rainbow six|overwatch|"
              r"rocket league|call of duty|starcraft|mobile legends|honor of kings|pubg)")








############################################################
# study_connect
############################################################
#
# The study's DuckDB connection inside the brief's budget
# (2 threads, 8 GB), spilling to cache/tmp under a hard
# spill cap, UTC timestamps, with the compact-tape macros:
#
#   is_maker(f), is_buy(f), is_tok1(f) — booleans
#   long1(f)   — +1 = long token1 (BUY token1 / SELL token2)
#   p1(f, price) — the token1-equivalent price
#
# Used by:
#   - every numbered script of this study
############################################################

def study_connect(threads=int(os.environ.get("INS_THREADS", 2)), memory="8GB"):
    os.makedirs(RESULTS, exist_ok=True)
    os.makedirs(TMP, exist_ok=True)
    # numpy / scipy thread pools obey the same cap
    threadpool_limits(limits=threads)
    con = connect(threads=threads, memory=memory, temp=TMP)
    con.execute("SET TimeZone = 'UTC'")
    con.execute(f"SET max_temp_directory_size = '{MAX_SPILL}'")
    con.execute(f"CREATE OR REPLACE MACRO is_maker(f) AS (f & {F_MAKER}) <> 0")
    con.execute(f"CREATE OR REPLACE MACRO is_buy(f) AS (f & {F_BUY}) <> 0")
    con.execute(f"CREATE OR REPLACE MACRO is_tok1(f) AS (f & {F_TOK1}) <> 0")
    con.execute("CREATE OR REPLACE MACRO long1(f) AS CASE WHEN is_buy(f) = is_tok1(f) THEN 1 ELSE -1 END")
    con.execute("CREATE OR REPLACE MACRO p1(f, price) AS CASE WHEN is_tok1(f) THEN price ELSE 1 - price END")
    return con








############################################################
# buckets
############################################################
#
# The market buckets a per-bucket stage processes: all of
# them, or the INS_BUCKETS smoke-test subset.
#
# Used by:
#   - 02_tape.py, 04_wallets.py, 05_probes.py
############################################################

def buckets():
    if ONLY_BUCKETS:
        return [int(x) for x in ONLY_BUCKETS.split(",")]
    return list(range(N_BUCKETS))








############################################################
# tape_path
############################################################
#
# Glob of one bucket of an era's compact tape (02_tape.py
# writes the hive layout tape_<era>/b=<k>/*.parquet), or of
# all of them.
#
# Used by:
#   - 02_tape.py, 04_wallets.py, 05_probes.py
############################################################

def tape_path(era, bucket=None):
    if bucket is None:
        return f"{TAPE_DIR[era]}/*/*.parquet"
    return f"{TAPE_DIR[era]}/b={bucket}/*.parquet"








############################################################
# save
############################################################
#
# Writes one results table as results/<name>.csv (floats
# rounded to 6 decimals to keep the folder small) and echoes
# it, so the console log of a run shows every number that
# lands in the findings.
#
# Used by:
#   - every numbered script of this study
############################################################

def save(df, name, echo=True, index=False):
    os.makedirs(RESULTS, exist_ok=True)
    df.round(6).to_csv(f"{RESULTS}/{name}.csv", index=index)
    if echo:
        with pd.option_context("display.width", 250, "display.max_columns", 60, "display.max_rows", 500):
            print(f"\n== {name} ({len(df)} rows)", flush=True)
            print(df.round(4).to_string(index=index), flush=True)








############################################################
# log
############################################################
#
# Timestamped progress line, flushed at once so a monitor
# tailing the container output sees it immediately.
#
# Used by:
#   - every numbered script of this study
############################################################

def log(msg):
    print(f"[{pd.Timestamp.now(tz='UTC'):%H:%M:%S}] {msg}", flush=True)








############################################################
# cluster_bootstrap
############################################################
#
# Percentile bootstrap CI of a ratio statistic
# sum(num) / sum(den) with resampling over CLUSTERS (event
# ids), as a Poisson(1) bootstrap on the cluster totals:
# each replicate reweights every cluster by an independent
# Poisson(1) draw. `alpha` sets the two-sided level (0.05 →
# the 95% CI; a Bonferroni level passes alpha / K). Returns
# (point, lo, hi).
#
# Used by:
#   - follow_stats (below), 08_cases.py
############################################################

def cluster_bootstrap(num, den, cluster, n_boot=2000, alpha=0.05, seed=7):
    frame = pd.DataFrame({"num": np.asarray(num, float), "den": np.asarray(den, float), "c": np.asarray(cluster)})
    g = frame.groupby("c", sort=False)[["num", "den"]].sum()
    n, d = g["num"].to_numpy(), g["den"].to_numpy()
    point = n.sum() / d.sum() if d.sum() else np.nan
    if len(g) < 2:
        return point, np.nan, np.nan
    rng = np.random.default_rng(seed)
    reps = []
    # replicates in chunks keep the weight matrix small
    # (chunk × clusters) even for 10^5 clusters
    chunk = max(1, min(n_boot, 5_000_000 // len(g)))
    for start in range(0, n_boot, chunk):
        w = rng.poisson(1.0, (min(chunk, n_boot - start), len(g)))
        dd = w @ d
        reps.append(np.where(dd > 0, (w @ n) / np.where(dd > 0, dd, 1), np.nan))
    lo, hi = np.nanpercentile(np.concatenate(reps), [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return point, lo, hi








############################################################
# load_fees
############################################################
#
# The measured taker fee schedule (03_fees.py): fee $ per $
# of notional by period × category × price decile of the
# bought token, for taker BUYs. period 'design' pools the
# validation months (it prices the fee-less V1 tape and the
# validation run); test months carry their own cells
# ('2026-07' …). Empty frame before 03 has run.
#
# Used by:
#   - fee_rate (below)
############################################################

def load_fees():
    if not os.path.exists(FEES_PATH):
        return pd.DataFrame(columns=["period", "category", "price_bin", "rate", "n"])
    return pd.read_parquet(FEES_PATH)








############################################################
# fee_rate
############################################################
#
# Vectorized taker fee per $ of notional for follow trades:
# the cell (period, category, price decile of the entry),
# else the pooled-category cell of that period and decile,
# else FEE_FALLBACK. `period` is a scalar or an array of
# period labels ('design' or a test month 'YYYY-MM').
#
# Used by:
#   - follow_frame (below)
############################################################

def fee_rate(fees, period, category, price):
    price_bin = np.clip(np.floor(np.asarray(price, float) * 10), 0, 9).astype(int)
    frame = pd.DataFrame({"period": period, "category": np.asarray(category), "price_bin": price_bin})
    cell = fees[fees.category != "all"][["period", "category", "price_bin", "rate"]]
    pooled = fees[fees.category == "all"][["period", "price_bin", "rate"]].rename(columns={"rate": "rate_all"})
    out = frame.merge(cell, on=["period", "category", "price_bin"], how="left").merge(
        pooled, on=["period", "price_bin"], how="left")
    return out.rate.fillna(out.rate_all).fillna(FEE_FALLBACK).to_numpy()








############################################################
# follow_frame
############################################################
#
# Adds the follow-trade economics at each delay to a frame
# of resolved signals (columns q_ask_<d>, payoff, category
# and `fee_period`): fee_<d> = the fee rate at the entry,
# ret_<d> = payoff / (entry · (1 + fee)) − 1 = net return
# per $ held to resolution, gross_<d> the same before fees,
# and ret_all_<d> at the all-side maker VWAP (the market
# price; optimistic for a taker by about half the spread).
# Entries outside (0, 1) — no buy-side fill in the window —
# stay NaN.
#
# Used by:
#   - 06_design.py, 07_test.py, 08_cases.py
############################################################

def follow_frame(df, fees):
    df = df.copy()
    for d in DELAYS:
        q = df[f"q_ask_{d}"].where((df[f"q_ask_{d}"] > 0) & (df[f"q_ask_{d}"] < 1))
        f = fee_rate(fees, df.fee_period.to_numpy(), df.category.to_numpy(), q.fillna(0.5).to_numpy())
        df[f"fee_{d}"] = np.where(q.notna(), f, np.nan)
        df[f"ret_{d}"] = df.payoff / (q * (1 + df[f"fee_{d}"])) - 1
        df[f"gross_{d}"] = df.payoff / q - 1
        qa = df[f"q_all_{d}"].where((df[f"q_all_{d}"] > 0) & (df[f"q_all_{d}"] < 1))
        fa = fee_rate(fees, df.fee_period.to_numpy(), df.category.to_numpy(), qa.fillna(0.5).to_numpy())
        df[f"ret_all_{d}"] = df.payoff / (qa * (1 + fa)) - 1
    return df








############################################################
# follow_stats
############################################################
#
# One summary row for a set of follow bets (one bet = $1 at
# the entry, held to resolution): counts (signals, bets,
# distinct events), the win rate vs the mean entry price,
# the net return per $ with its event-clustered bootstrap
# CI at every delay (plus the Bonferroni-level lower bound
# when `alpha_strict` is given), the gross return, the
# all-side-VWAP variant, the fee paid, and capacity (median
# and total buy-side USD within CAP_SLIP of the entry over
# the following ENTRY_WINDOW at the headline delay).
#
# Used by:
#   - 06_design.py, 07_test.py
############################################################

def follow_stats(g, cluster="eid", n_boot=2000, alpha_strict=None):
    row = {"signals": int(g.n_signals.sum()) if "n_signals" in g else len(g), "bets": len(g),
           "events": int(g[cluster].nunique()), "markets": int(g.mid.nunique())}
    if len(g) == 0:
        return row
    d0 = DELAYS[0]
    ok = g[g[f"ret_{d0}"].notna()]
    row["filled"] = len(ok)
    row["fill_rate"] = len(ok) / len(g)
    if len(ok) < 2:
        return row
    row["events_filled"] = int(ok[cluster].nunique())
    won = (ok.payoff == 1).astype(float)
    row["win_rate"] = won.mean()
    row["mean_entry"] = ok[f"q_ask_{d0}"].mean()
    row["win_over_entry"] = row["win_rate"] / row["mean_entry"]
    row["mean_fee"] = ok[f"fee_{d0}"].mean()
    for d in DELAYS:
        h = g[g[f"ret_{d}"].notna()]
        if len(h) < 2:
            continue
        pt, lo, hi = cluster_bootstrap(h[f"ret_{d}"], np.ones(len(h)), h[cluster], n_boot=n_boot)
        row.update({f"ret_{d}": pt, f"lo_{d}": lo, f"hi_{d}": hi, f"n_{d}": len(h)})
        if d == d0:
            row[f"gross_{d}"] = h[f"gross_{d}"].mean()
            if alpha_strict:
                row[f"lo_strict_{d}"] = cluster_bootstrap(h[f"ret_{d}"], np.ones(len(h)), h[cluster],
                                                          n_boot=n_boot, alpha=alpha_strict)[1]
    a = g[g[f"ret_all_{d0}"].notna()]
    if len(a) >= 2:
        row[f"ret_all_{d0}"] = a[f"ret_all_{d0}"].mean()
    if f"cap_{d0}" in ok:
        row["cap_median"] = ok[f"cap_{d0}"].median()
        row["cap_total"] = ok[f"cap_{d0}"].sum()
        row["cap_ex_self_median"] = ok[f"cap_ex_self_{d0}"].median()
        row["cap_ex_self_total"] = ok[f"cap_ex_self_{d0}"].sum()
    return row








############################################################
# derive
############################################################
#
# The rule inputs computed from a probe frame — every one
# known at the probe's time t (the follow entry starts at
# t + 30 s at the earliest):
#
#   impact   q_post − q_pre: cents the order swept the price
#   share24  order USD / maker USD of the prior 24h
#            (no prior volume → $1, i.e. the order IS the
#            market)
#   drift6/24 q_pre − q_6h / q_24h: the price drift into t
#   age_t0   wallet age at the episode start (episodes) /
#            at the fill (taker probes)
#   fresh    age_t0 ≤ 7 days and ≤ 2 prior markets (the
#            traders study's definition)
#   h_end    hours to the SCHEDULED end (NaN: none known)
#   entering the wallet's first fill in this market is at
#            most an hour old
#   res_tc / mo_tc  the informedness t-scores, clipped to
#            ±20 and NaN unless ≥ 5 observations and ≥ 20
#            fills
#
# h_res (hours to the actual resolution) is EX POST and
# only ever used to describe signals.
#
# Used by:
#   - 06_design.py, 07_test.py, 08_cases.py
############################################################

def derive(df):
    df = df.copy()
    df["impact"] = df.q_post - df.q_pre
    df["share24"] = df.usd / df.v24.fillna(0).clip(lower=1)
    df["drift6"] = df.q_pre - df.q_6h
    df["drift24"] = df.q_pre - df.q_24h
    df["age_t0"] = np.where(df.t0.notna(), df.age - (df.epoch - df.t0.astype("float64")), df.age)
    df["fresh"] = (df.age_t0 <= 7 * 86400) & (df.prior <= 2)
    df["h_end"] = (df.end_epoch - df.epoch) / 3600
    df["h_res"] = (df.res_epoch.astype("float64") - df.epoch) / 3600
    df["entering"] = (df.epoch - df.m_first) <= 3600
    for k in ("res", "mo"):
        ok = (df[f"{k}_n"].astype("float64") >= 5) & (df[f"{k}_fills"] >= 20)
        df[f"{k}_tc"] = df[f"{k}_t"].clip(-20, 20).where(ok)
    return df








############################################################
# rule_mask
############################################################
#
# The probes a rule flags, from its family and parameters
# (06_design.py builds the grid of these, 07_test.py holds
# the pre-registered ones). Families:
#
#   F1 fresh longshot  — episode probe `kind` ('ep1k' /
#                        'ep5k'): fresh wallet, episode VWAP
#                        so far ≤ qmax (the traders flag)
#   F2 price impact    — a taker buy that swept ≥ imp, was
#                        ≥ share of the prior-24h maker USD,
#                        in a market with ≤ vmax of it, at
#                        qmin ≤ q_post ≤ qmax
#   F3 first fill      — the wallet's first-ever fill is a
#                        taker buy ≥ zmin at ≤ qmax
#   F4 build-up        — ≥ nmin distinct wallets bought the
#                        token for ≥ umin over the last h
#                        hours, the price drifted up ≥ dmin
#                        and is ≤ qmax
#   F4r repeat buyer   — the probe wallet itself bought ≥
#                        nmin times for ≥ umin in 6h, drift ≥
#                        dmin, price ≤ qmax
#   F5 informed        — a wallet whose `score` ('res' /
#                        'mo') t ≥ tmin as of t buys ≥ zmin at
#                        qmin ≤ q_own ≤ qmax in a market with
#                        ≤ vmax prior-24h maker USD (`enter`:
#                        its first fill there is ≤ 1h old)
#   F5w longshot winner — a wallet with a won longshot public
#                        before t buys ≥ zmin at ≤ qmax
#
# Optional `cats` restricts to categories, `hmax` to probes
# at most that many hours before the scheduled end (only
# where one is known).
#
# Used by:
#   - 06_design.py, 07_test.py
############################################################

def rule_mask(df, family, p):
    taker = df.kind == "taker"
    if family == "F1":
        m = (df.kind == p["kind"]) & df.fresh & (df.q_own <= p["qmax"])
    elif family == "F2":
        m = (taker & (df.impact >= p["imp"]) & (df.share24 >= p["share"]) & (df.v24.fillna(0) <= p["vmax"])
             & (df.q_post >= p.get("qmin", 0)) & (df.q_post <= p["qmax"]))
    elif family == "F3":
        m = taker & (df.age == 0) & (df.usd >= p["zmin"]) & (df.q_own <= p["qmax"])
    elif family == "F4":
        h = p["h"]
        m = (taker & (df[f"nb_{h}h"] >= p["nmin"]) & (df[f"ub_{h}h"] >= p["umin"]) & (df[f"drift{h}"] >= p["dmin"])
             & (df.q_pre <= p["qmax"]))
    elif family == "F4r":
        m = (taker & (df.own_n_6h >= p["nmin"]) & (df.own_u_6h >= p["umin"]) & (df.drift6 >= p["dmin"])
             & (df.q_pre <= p["qmax"]))
    elif family == "F5":
        m = (taker & (df[f"{p['score']}_tc"] >= p["tmin"]) & (df.usd >= p["zmin"]) & (df.v24.fillna(0) <= p["vmax"])
             & (df.q_own >= p.get("qmin", 0)) & (df.q_own <= p.get("qmax", 1)))
        if p.get("enter"):
            m &= df.entering
    elif family == "F5w":
        m = taker & (df.lsw_n >= 1) & (df.usd >= p["zmin"]) & (df.q_own <= p["qmax"])
    else:
        raise ValueError(family)
    if p.get("cats"):
        m &= df.category.isin(p["cats"])
    if p.get("hmax"):
        m &= df.h_end <= p["hmax"]
    return m.fillna(False).astype(bool)








############################################################
# first_bets
############################################################
#
# One follow bet per (market, token) and rule: the rule's
# FIRST flagged probe there (later flags in the same market
# and direction add nothing a follower could act on twice);
# n_signals counts all of them.
#
# Used by:
#   - 06_design.py, 07_test.py
############################################################

def first_bets(df):
    df = df.sort_values(["epoch", "block", "li"])
    n = df.groupby(["mid", "s"]).size().rename("n_signals")
    return df.drop_duplicates(["mid", "s"]).join(n, on=["mid", "s"])








############################################################
# capacity
############################################################
#
# What a follower could actually have bought: per bet, the
# buy-side maker USD of [t + 30 s, t + 630 s) at most
# CAP_SLIP above its entry (cap_30), and the same without
# the signal wallet's own continued buying (cap_ex_self_30;
# V2 only — the V1 tape has no counterparty, so it equals
# cap_30 there). One tape bucket at a time; per bet the
# window is an index range of the bucket's (market, side,
# epoch)-sorted buy-side fills (a SQL range join explodes
# on markets with thousands of bets and millions of fills).
#
# Used by:
#   - 06_design.py, 07_test.py
############################################################

def capacity(con, bets, era):
    d0 = DELAYS[0]
    cols = [f"cap_{d0}", f"cap_ex_self_{d0}"]
    if not os.path.isdir(TAPE_DIR[era]):
        # the tape is pruned once the study is done: rerunning
        # 06 / 07 without it leaves capacity empty
        log(f"capacity: no {era} tape on disk — left empty")
        return bets.assign(**{c: np.nan for c in cols})
    b = bets[["mid", "s", "epoch", "wid"]].assign(entry=bets[f"q_ask_{d0}"]).dropna(subset=["entry"])
    b = b.drop_duplicates(["mid", "s", "epoch", "wid"])
    parts = []
    for k in sorted({int(m) % N_BUCKETS for m in b.mid}):
        bk = b[b.mid % N_BUCKETS == k].reset_index(drop=True)
        con.register("cap_bets", bk)
        f = con.execute(f"""
            SELECT mid::BIGINT AS mid, (-long1(flags) + 1) // 2 AS side, epoch::BIGINT AS epoch, usd::DOUBLE AS usd,
                   coalesce(cwid, 0) AS cwid,
                   CASE WHEN long1(flags) = -1 THEN p1(flags, price) ELSE 1 - p1(flags, price) END AS q
            FROM read_parquet('{tape_path(era, k)}')
            WHERE is_maker(flags) AND mid IN (SELECT DISTINCT mid FROM cap_bets)
            ORDER BY mid, side, epoch
        """).fetchnumpy()
        con.unregister("cap_bets")
        key = ((f["mid"] * 2 + f["side"].astype(np.int64)) << 32) | f["epoch"]
        bkey = (bk.mid.to_numpy(np.int64) * 2 + (bk.s.to_numpy(np.int64) + 1) // 2) << 32
        be = bk.epoch.to_numpy(np.int64)
        lo = np.searchsorted(key, bkey | (be + d0), "left")
        hi = np.searchsorted(key, bkey | (be + d0 + ENTRY_WINDOW), "left")
        q, usd, cwid = f["q"], f["usd"], f["cwid"]
        top, wid = bk.entry.to_numpy() + CAP_SLIP, bk.wid.to_numpy(np.uint64)
        cap, cap_ex = np.zeros(len(bk)), np.zeros(len(bk))
        for i in np.nonzero(hi > lo)[0]:
            sl = slice(lo[i], hi[i])
            m = q[sl] <= top[i]
            cap[i] = usd[sl][m].sum()
            cap_ex[i] = usd[sl][m & (cwid[sl] != wid[i])].sum()
        parts.append(bk[["mid", "s", "epoch", "wid"]].assign(**{cols[0]: cap, cols[1]: cap_ex}))
    if not parts:
        return bets.assign(**{c: np.nan for c in cols})
    return bets.merge(pd.concat(parts), on=["mid", "s", "epoch", "wid"], how="left")








############################################################
# add_subcat
############################################################
#
# A finer label for the conditioning tables: 'esports'
# (lower-tier matches are the classic fixing worry; the
# questions start with the game's name) within sports,
# else the category itself. Joins the question text from
# the market table by mid.
#
# Used by:
#   - 06_design.py, 07_test.py
############################################################

def add_subcat(df, markets):
    q = markets.set_index("mid").question.reindex(df.mid).str.lower().fillna("")
    esports = q.str.contains(ESPORTS_RE, regex=True).to_numpy()
    return df.assign(subcat=np.where(esports, "esports", df.category.to_numpy()))
