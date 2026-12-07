############################################################
#  [*] structure_v2/12_arbitrageurs — Q1: who trades the
#      neg-risk sets as sets, how fast, and what they earn
#
#  A SET EVENT is a (wallet, neg-risk set) in which the
#  wallet entered >= 3 of the set's legs within 1 hour (the
#  traders study's arbitrageur signature, research/traders/
#  03_wallet_features.py). Per set event: legs, entry spread
#  (last minus first leg entry — how fast the set is
#  assembled), direction (all legs net long Yes = a Yes
#  basket, all net short = a No basket, else mixed), $
#  volume, maker share, and resolved PnL:
#
#    V1 — from the shared wallet_market cache: cash + win1 ·
#         tok1 (fee-free era, gross)
#    V2 — from trades_v2 (design window: fills before
#         2026-07-01): cash + fee_cash + win1 · tok1, i.e.
#         NET of the fee every fill paid
#
#  Arbitrageur-like WALLETS: >= 5 set events and set events
#  >= 30% of the wallet's volume (traders' rule).
#
#  Speed: for every opportunity (V1: each gross0 episode of
#  06_sets.py — V1 had no fee; V2 design: the acted episodes
#  of the base rule, net of the measured fees), the first
#  taker fill on one of the set's legs in the closing
#  direction (buying Yes for a Yes-basket episode, selling
#  Yes / buying No for a No basket) at or after its start:
#  latency, taker, and whether it is a set-event wallet.
#
#  Outputs: cache/set_events_<era>.parquet (the set events,
#  read by 13_test.py); results/arb_set_events.csv (per era × direction:
#  events, wallets, $, PnL per $ with a set-clustered CI),
#  arb_wallets.csv (arbitrageur-like wallets per era),
#  arb_top_wallets.csv (top 25 by set PnL per era),
#  arb_spread.csv (entry-spread quantiles), arb_latency.csv
#  (episode closers per era).
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/structure_v2/12_arbitrageurs.py [v1|v2]
############################################################


import importlib
import os
import sys

import numpy as np
import pandas as pd

from structure_lib import CACHE, MARKETS_PATH, TEST_START, WALLET_MARKET_FILE, cluster_means, log, open_con, save

gt = importlib.import_module("05_group_tape")

SET_MIN_LEGS = 3
SET_WINDOW_S = 3600
ARB_MIN_EVENTS, ARB_MIN_SHARE = 5, 0.3








############################################################
# legs_table
############################################################
#
# Temp table `legs`: condition_id → set gid, mkt, win1, and
# whether every traded leg of the set is resolved.
#
# Used by:
#   - main (below)
############################################################

def legs_table(con):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE legs AS
        SELECT g.gid, g.mkt, m.condition_id, m.win1, m.category,
               bool_and(m.win1 IS NOT NULL) OVER (PARTITION BY g.gid) AS set_resolved
        FROM read_parquet('{gt.GROUPS_PATH}') g JOIN read_parquet('{MARKETS_PATH}') m USING (mkt)
        WHERE g.kind = 'set'
    """)








############################################################
# wallet_legs_v1
############################################################
#
# Temp table `wl` (one row per wallet × set leg) from the
# shared V1 wallet_market cache, and `wtot` (wallet total
# volume over every market).
#
# Used by:
#   - main (below)
############################################################

def wallet_legs_v1(con):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE wl AS
        SELECT w.address, l.gid, l.mkt, l.win1, l.set_resolved, l.category, w.first_epoch, w.n_trades, w.n_maker,
               w.usd_vol, w.usd_maker, w.cash, w.tok1, 0.0 AS fee_cash
        FROM read_parquet('{WALLET_MARKET_FILE}') w JOIN legs l USING (condition_id)
    """)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE wtot AS
        SELECT address, sum(usd_vol) AS usd_total FROM read_parquet('{WALLET_MARKET_FILE}') GROUP BY 1
    """)








############################################################
# wallet_legs_v2
############################################################
#
# The same two tables from trades_v2 rows of the design
# window (each row is the wallet's own fill, brief rule 1),
# with the fee each fill paid.
#
# Used by:
#   - main (below)
############################################################

def wallet_legs_v2(con):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE wl AS
        SELECT t.address, l.gid, l.mkt, any_value(l.win1) AS win1, any_value(l.set_resolved) AS set_resolved,
               any_value(l.category) AS category, min(t.epoch) AS first_epoch, count(*) AS n_trades,
               count(*) FILTER (WHERE t.role = 'maker') AS n_maker, sum(t.usd) AS usd_vol,
               coalesce(sum(t.usd) FILTER (WHERE t.role = 'maker'), 0) AS usd_maker,
               sum(t.cash) AS cash, sum(t.tok1) AS tok1, sum(t.fee_cash) AS fee_cash
        FROM trades_v2 t JOIN legs l USING (condition_id)
        WHERE t.epoch < {TEST_START}
        GROUP BY t.address, l.gid, l.mkt
    """)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE wtot AS
        SELECT address, sum(usd) AS usd_total FROM trades_v2 WHERE epoch < {TEST_START} GROUP BY 1
    """)








############################################################
# set_events
############################################################
#
# (wallet, set) aggregates from `wl`; set events flagged.
# PnL only for sets whose traded legs all resolved.
#
# Used by:
#   - main (below)
############################################################

def set_events(con):
    return con.execute(f"""
        SELECT address, gid, min(category) AS category, count(*) AS n_legs,
               max(first_epoch) - min(first_epoch) AS spread, min(first_epoch) AS t_first,
               sum(usd_vol) AS usd, sum(usd_maker) AS usd_maker,
               count(*) FILTER (WHERE tok1 > 0.5) AS n_long, count(*) FILTER (WHERE tok1 < -0.5) AS n_short,
               CASE WHEN bool_and(set_resolved) THEN sum(cash + fee_cash + win1 * tok1) END AS pnl,
               CASE WHEN bool_and(set_resolved) THEN sum(cash + win1 * tok1) END AS pnl_gross,
               sum(fee_cash) AS fee_cash,
               sum(greatest(-cash, 0)) AS outlay
        FROM wl GROUP BY address, gid
        HAVING count(*) >= {SET_MIN_LEGS} AND max(first_epoch) - min(first_epoch) <= {SET_WINDOW_S}
    """).df()








############################################################
# summarize
############################################################
#
# The per-era result tables from the set events and wallet
# totals.
#
# Used by:
#   - main (below)
############################################################

def summarize(con, era, ev):
    ev["direction"] = np.select([ev.n_long == ev.n_legs, ev.n_short == ev.n_legs], ["yes_basket", "no_basket"], "mixed")
    ev["ret"] = ev.pnl / ev.usd
    ev["cluster"] = ev.gid
    r = ev[ev.pnl.notna() & (ev.usd > 0)]
    t = pd.concat([cluster_means(r, ["direction"], "ret", w="usd"), cluster_means(r.assign(direction="ALL"), ["direction"], "ret", w="usd")])
    agg = pd.concat([ev, ev.assign(direction="ALL")]).groupby("direction").agg(
        events=("gid", "size"), sets=("gid", "nunique"), wallets=("address", "nunique"), usd=("usd", "sum"),
        maker_share=("usd_maker", lambda s: s.sum()), pnl=("pnl", "sum"), pnl_gross=("pnl_gross", "sum"),
        fee=("fee_cash", "sum")).reset_index()
    agg["maker_share"] = agg.maker_share / agg.usd
    out = agg.merge(t.rename(columns={"mean": "pnl_per_usd", "lo": "lo", "hi": "hi"})[["direction", "pnl_per_usd", "lo", "hi"]], on="direction")
    sp = ev.groupby("direction").spread.quantile([0.1, 0.5, 0.9]).unstack().reset_index()
    sp.columns = ["direction", "spread_p10", "spread_p50", "spread_p90"]


    # STEP 1: arbitrageur-like wallets
    # ================================
    wt = con.execute("SELECT * FROM wtot").df()
    w = ev.groupby("address").agg(n_set_events=("gid", "size"), usd_set=("usd", "sum"), pnl_set=("pnl", "sum"),
                                  fee_set=("fee_cash", "sum")).reset_index().merge(wt, on="address")
    w["set_share"] = w.usd_set / w.usd_total
    arb = w[(w.n_set_events >= ARB_MIN_EVENTS) & (w.set_share >= ARB_MIN_SHARE)]
    wa = pd.DataFrame([{"era": era, "wallets_any_set_event": len(w), "arb_wallets": len(arb),
                        "arb_usd_set": arb.usd_set.sum(), "arb_pnl_set": arb.pnl_set.sum(), "arb_fee_set": arb.fee_set.sum(),
                        "all_usd_set": w.usd_set.sum(), "all_pnl_set": w.pnl_set.sum(),
                        "top10_usd_share": w.nlargest(10, "usd_set").usd_set.sum() / w.usd_set.sum(),
                        "top10_pnl": w.nlargest(10, "pnl_set").pnl_set.sum()}])
    top = w.nlargest(25, "pnl_set").assign(era=era, address=lambda d: d.address.str[:10] + "…")
    return out.assign(era=era), sp.assign(era=era), wa, top








############################################################
# closer_episodes
############################################################
#
# The opportunities whose closers are looked up: V1 — every
# gross0 episode of 06_sets.py (V1 charged no fee, so any
# sum off 1 was an arbitrage); V2 (design) — the acted
# episodes of the base rule as 07_sets_report defines it
# (gross0, base latency, net edge at the signal > 0 under
# the measured fees).
#
# Used by:
#   - closers (below)
############################################################

def closer_episodes(con, era):
    rep = importlib.import_module("07_sets_report")
    if era == "v1":
        e = rep.read_parts("v1", "all", "episodes")
        if e.empty:
            return e
        e = e[e.crit == "gross0"][["gid", "basket", "t_start", "t_end", "dev_start"]]
    else:
        x = rep.read_parts("v2", "design", "execs")
        if x.empty:
            return x
        x = rep.exec_returns(x, rep.set_meta(con))
        x = x[(x.crit == "gross0") & (x.lat == "base") & (x.edge_signal > 0)]
        e = x.assign(t_end=x.t_start + x.dur, dev_start=x.dev_signal)[["gid", "basket", "t_start", "t_end", "dev_start"]]
    e = e.reset_index(drop=True)
    e["eid"] = np.arange(len(e))
    e["dir"] = np.where(e.basket == "yes", 1, -1)
    return e








############################################################
# closers
############################################################
#
# For each opportunity: the FIRST taker fill on any leg of
# its set in the closing direction (buying Yes for a yes
# basket, selling Yes / buying No for a no basket) — an
# ASOF join per (set, direction) — kept if within 10
# minutes: its latency, its taker, and whether that taker
# is a set-event wallet of the era. Two versions: AT the
# start (the fill that opened the episode counts: in a
# sweep, the arbitrageur taking it) and strictly AFTER it
# (the next taker to act on what was left). Several takers
# in the same second count as the smallest address hash,
# so reruns agree.
#
# Used by:
#   - main (below)
############################################################

def closers(con, era, ev):
    e = closer_episodes(con, era)
    if e.empty:
        return pd.DataFrame()
    con.register("eps", e)
    src = "trades_v" if era == "v1" else f"(SELECT * FROM trades_v2 WHERE epoch < {TEST_START + 600})"
    con.register("evw", pd.DataFrame({"address": ev.address.unique()}))
    sw = set(con.execute("SELECT hash(address) FROM evw").fetchnumpy()["hash(address)"].tolist())
    out = []
    for kind, op in (("at_start", "<="), ("after_start", "<")):
        # addresses travel as 64-bit hashes: the taker side of
        # the V1 join is ~10^8 rows and the strings would not fit
        x = con.execute(f"""
            WITH tk AS (
                SELECT l.gid, t.epoch, t.long1, min(hash(t.address)) AS taker
                FROM {src} t JOIN legs l USING (condition_id)
                WHERE t.role = 'taker'
                GROUP BY 1, 2, 3
            )
            SELECT e.eid, e.basket, e.t_start, e.t_end, e.dev_start, tk.epoch - e.t_start AS latency, tk.taker
            FROM eps e ASOF JOIN tk ON e.gid = tk.gid AND e.dir = tk.long1 AND e.t_start {op} tk.epoch
        """).df()
        x = x[x.latency <= 600]
        x["set_wallet"] = x.taker.isin(sw)
        x["closed_by_end"] = x.latency <= (x.t_end - x.t_start)
        out.append(x.assign(kind=kind))
    return pd.concat(out, ignore_index=True).assign(n_eps=len(e))








############################################################
# main
############################################################
#
# Per era: legs → wallet legs → set events → tables; V2
# adds the episode latency table.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    eras = sys.argv[1:] or ["v1", "v2"]
    con = open_con()
    legs_table(con)
    outs = {k: [] for k in ("ev", "sp", "wa", "top", "lat")}
    for era in eras:
        (wallet_legs_v1 if era == "v1" else wallet_legs_v2)(con)
        ev = set_events(con)
        log(f"{era}: {len(ev):,} set events, {ev.address.nunique():,} wallets")
        ev[["address", "gid", "t_first", "n_legs", "usd", "pnl"]].to_parquet(f"{CACHE}/set_events_{era}.parquet", index=False)
        o = summarize(con, era, ev)
        for k, v in zip(("ev", "sp", "wa", "top"), o):
            outs[k].append(v)
        lat = closers(con, era, ev)
        if not lat.empty:
            q = lat.groupby(["kind", "basket"]).agg(closed=("eid", "size"), latency_p10=("latency", lambda s: s.quantile(0.1)),
                                                    latency_p50=("latency", "median"), latency_p90=("latency", lambda s: s.quantile(0.9)),
                                                    set_wallet_share=("set_wallet", "mean"),
                                                    closed_within_episode=("closed_by_end", "mean"),
                                                    distinct_takers=("taker", "nunique")).reset_index()
            q["episodes"] = q.basket.map(closer_episodes(con, era).basket.value_counts())
            q["top10_taker_share"] = [lat[(lat.kind == k) & (lat.basket == b)].taker.value_counts().head(10).sum()
                                      / max(((lat.kind == k) & (lat.basket == b)).sum(), 1) for k, b in zip(q.kind, q.basket)]
            outs["lat"].append(q.assign(era=era))
    save(pd.concat(outs["ev"]), "arb_set_events")
    save(pd.concat(outs["sp"]), "arb_spread")
    save(pd.concat(outs["wa"]), "arb_wallets")
    save(pd.concat(outs["top"]), "arb_top_wallets", max_rows=50)
    if outs["lat"]:
        save(pd.concat(outs["lat"]), "arb_latency")








if __name__ == "__main__":
    main()
