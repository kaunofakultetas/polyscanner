############################################################
#  [*] 07_test — THE one pre-registered test
#
#  PRE-REGISTRATION — frozen 2026-10-12 17:10 UTC from
#  06_design.py's design tables (results/design_*.csv) and
#  its frozen inputs (cache/test_inputs/, written 2026-10-12
#  16:52 UTC; SHA-256 pinned in FROZEN_SHA256 below and
#  checked before anything is read), BEFORE any outcome of
#  the test window was computed. A FLOWS_DRYRUN run on the
#  design window (June) checked the code; its numbers were
#  thrown away. Nothing below may change after the freeze.
#  Run ONCE, with FLOWS_TOUCH_TEST=1, after 01_fetch has
#  reached the export and 02_flows.py and 04_entities.py
#  have been rerun on all shards.
#
#  Test window: fills and signals 2026-07-01 00:00 ≤ t <
#  2026-10-01 00:00 UTC, in markets resolved on chain by
#  2026-10-10 16:00 UTC (the markets_v2 export). Skill
#  outcomes use 0 / 1 resolutions (as production's score).
#
#  Entities (flows_common, frozen): wallets linked by a
#  plain pUSD transfer, a shared deposit route or a shared
#  payer (in-tx behind a routed deposit, or the sender of
#  USDC.e / USDC into the wallet), each movement ≥ $1;
#  relay-fee transfers, cash-out addresses, dust and
#  Polymarket's contracts never link. An address with more
#  than K_MAIN = 5 distinct linked addresses before t is a
#  hub at t and carries no link (K_MAIN by the rule fixed
#  before any flow was read: 10 unless the design graph
#  percolates there — at K = 10 its largest entity holds
#  1,769 wallets, over the 1,000 bound — then 5). An entity
#  is a connected component of the active links as of the
#  decision time: for H1 / H2, 2026-07-01 00:00 (links
#  before it); for a signal at t, the snapshot at the UTC
#  day start plus that day's links strictly before t.
#
#  H1 (rest = everything but crypto up/down; primary) and
#  H2 (crypto up/down): entity- vs wallet-level skill
#  selection.
#    rankings  frozen in cache/test_inputs/selection.parquet:
#              the production skill t-score (django/analytics/
#              skill.py — ROI over resolved positions in
#              clusters: event / neg-risk group / market,
#              up/down the window's end minute; K = 5 pooled
#              variance by turnover stratum; the VP fair-price
#              floor; ≥ 20 clusters) per WALLET and per ENTITY
#              (members' units pooled per cluster), on V1 + V2
#              positions in markets resolved before 07-01
#              (V2 PnL net of fees); the top 1,000 of each —
#              rest: 1,000 wallets vs 1,000 entities = 1,048
#              wallets; up/down: 1,000 vs 1,117
#    outcome   pooled ROI = Σ PnL / Σ turnover of the fills
#              the selected wallets (an entity: all its 07-01
#              members) made in the window, held to
#              resolution, PnL net of the fee each fill paid
#    statistic ROI(entity) − ROI(wallet); 95% CI from a
#              Poisson(1) bootstrap over the skill clusters,
#              both groups reweighted with the same draws
#              (4,000 replicates, seed 11)
#    PASS      the CI lower bound > 0 at K_MAIN; survives
#              multiple testing if the (1 − 0.05 / 2) bound is
#              > 0 too (K_total = 2: H1, H2)
#    design    the same comparison one step earlier (06-01
#              rankings, June fills, resolved by 07-10):
#              rest +1.80% [1.26, 2.38] vs +1.80% [1.26,
#              2.38], difference −0.00 pp [−0.01, +0.00]
#              (985 of the top-1,000 wallets shared); up/down
#              +0.55% vs +0.56%, +0.01 pp [−0.03, +0.04]. The
#              07-01 lists share 985 (rest) / 983 (up/down)
#              wallets: the expected difference is ~0
#
#  Follow rules: NONE registered. The design screen (06
#  header: a real split, ≥ 50 filled bets, ≥ 30 events,
#  mean > 0 and above the unsplit rule) found 0 of 90
#  entity-split cells of insiders_v2's fresh-wallet
#  families: at signal time 96–100% of every variant's
#  bets are unlinked (so the "split" is insiders_v2's rule,
#  whose test result is published), and the largest linked
#  cells hold 20–24 bets (F3 ≥ $1k ≤ 90c linked: 20 filled,
#  −16.6% [−50, +18]; F1 $1k ≤ 20c linked: 17 filled, +90%
#  [−100, +580]). Had one qualified, its bar would have
#  been the house one: event-clustered 95% CI of the mean
#  net return per $ at the +30 s real-fill entry (VWAP of
#  the buy-side maker fills of [t + 30 s, t + 630 s), the
#  measured taker fee of the bet's own month on top) above
#  0, the same mean minus 1.96 · max(SE_cluster, SE_null)
#  above 0 (SE_null = √Σ(1 − q)/q / n), ≥ 30 events.
#
#  Reported, never used to rescue a hypothesis: K = 10 and
#  25; each group's own ROI and CI; the wallet ranking with
#  its wallets' 07-01 entity siblings added; per-month
#  splits; the entity-status mix of the window's fresh-
#  wallet probes (linked / with history, win rate, entry,
#  follow return — descriptive).
#
#  The test window is the one research/insiders_v2,
#  makers_v2 and uma_v2 tested on; insiders_v2's unsplit R1
#  / R3 results there are published (R1 −19.0%, R3 +5.8%).
#  The skill selections registered here have not been
#  measured on it by anyone.
#
#    results/test_skill.csv, test_skill_by_month.csv,
#    test_status_mix.csv
#
#    FLOWS_TOUCH_TEST=1 research/flows_v2/run.sh 07_test.py
############################################################


import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

from flows_common import (
    study_connect, log, save, LinkGraph, group_roi_boot, load_edges, load_wallets, statuses, cell_row,
    CACHE, EDGES_PATH, MARKETS_PATH, INS_PROBES_V2, DESIGN_END, TEST_END, RES_EDGE, K_MAIN, KS, LINKS_MAIN,
    UNI,
)
from insiders_common import derive, rule_mask, first_bets, follow_frame, load_fees, cluster_bootstrap, DELAYS

TEST_INPUTS = f"{CACHE}/test_inputs"

# FLOWS_DRYRUN=1 (with FLOWS_RESULTS pointing at a scratch
# folder): the same code on the DESIGN window instead, to
# prove the script before its one real run
DRYRUN = bool(os.environ.get("FLOWS_DRYRUN"))

# (id, family, params, status, tau) — frozen at
# pre-registration (header): none qualified
RULES = []

# the frozen inputs, as written by 06_design.py (header)
FROZEN_SHA256 = {
    "selection.parquet": "350999fa1c401cfd06328e43ae79d4fa6ed1e01731267e8e14c0e4b7eb92ea35",
    "pool_s2.parquet": "b838a2de1571f046adf5821217af6f7eef470b568342410460a155505ba7efd2",
    "entities_K5_0701.parquet": "503ca57bbeb2e60b7c768f4a47a3d635ede9a411799192caf6a22db0f573e53f",
    "entities_K10_0701.parquet": "8cae2f2180fe288cfa1a413899f4a57c4131de953baec7da12a6b700dc0101fe",
    "entities_K25_0701.parquet": "e0dd7b4dc5f82653ce03a8db9470d1733e951f5a9c1d1821595d89179d517610",
}

# the pass bar (header)
MIN_EVENTS = 30
ALPHA = 0.05








############################################################
# window
############################################################
#
# The fills / signals window and the resolution edge: the
# test (07-01 → 10-01, resolved by 10-10 16:00), or, for a
# FLOWS_DRYRUN code check, June (resolved by 07-10).
#
# Used by:
#   - main (below)
############################################################

def window():
    if DRYRUN:
        from flows_common import DESIGN_MID, DESIGN_RES_EDGE
        return DESIGN_MID, DESIGN_END, DESIGN_RES_EDGE
    return DESIGN_END, TEST_END, RES_EDGE








############################################################
# check_inputs
############################################################
#
# The frozen design inputs must exist, byte for byte as
# frozen (FROZEN_SHA256), and the link graph must reach the
# end of the window — else the flows are not fetched (or not
# rebuilt by 02 / 04) that far, and every signal late in the
# window would look unlinked.
#
# Used by:
#   - main (below)
############################################################

def check_inputs(con, hi):
    if not os.path.exists(f"{TEST_INPUTS}/frozen.json"):
        sys.exit("07_test.py: cache/test_inputs is missing — run 06_design.py first")
    for name, digest in FROZEN_SHA256.items():
        with open(f"{TEST_INPUTS}/{name}", "rb") as f:
            if hashlib.sha256(f.read()).hexdigest() != digest:
                sys.exit(f"07_test.py: {name} is not the frozen file — the pre-registration no longer holds")
    frozen = json.load(open(f"{TEST_INPUTS}/frozen.json"))
    last = con.execute(f"SELECT max(greatest(s1, s2, s4)) FROM read_parquet('{EDGES_PATH}')").fetchone()[0]
    if last is None or last < hi - 3600:
        sys.exit(f"07_test.py: the edge list ends at {pd.Timestamp(last or 0, unit='s')} — fetch the flows to the "
                 f"export, then rerun 02_flows.py and 04_entities.py")
    return frozen








############################################################
# next_period
############################################################
#
# The outcome of the frozen skill selections: per (wallet,
# fill month, universe, cluster), the PnL net of fees and
# the turnover of the fills the given wallets made in [lo,
# hi), in 0 / 1 markets resolved by `res` — one pass over
# the V2 tape, restricted to those wallets.
#
# Used by:
#   - skill_test (below)
############################################################

def next_period(con, wids, lo, hi, res):
    con.register("np_sel", pd.DataFrame({"wid": np.unique(np.asarray(wids, dtype=np.uint64))}))
    nx = con.execute(f"""
        SELECT x.wid, x.month, m.uni, m.cid, sum(x.cash + m.win1 * x.tok1) AS pnl, sum(x.usd) AS usd, sum(x.fee) AS fee
        FROM (SELECT hash(t.address) AS wid, strftime(to_timestamp(t.epoch), '%Y-%m') AS month, t.condition_id,
                     sum(t.cash + t.fee_cash) AS cash, sum(t.tok1) AS tok1, sum(t.usd) AS usd, sum(t.fee) AS fee
              FROM trades_v2 t
              WHERE t.epoch >= {lo} AND t.epoch < {hi} AND hash(t.address) IN (SELECT wid FROM np_sel)
              GROUP BY 1, 2, 3) x
        JOIN read_parquet('{MARKETS_PATH}') m USING (condition_id)
        WHERE m.win1 IS NOT NULL AND m.known_epoch <= {res}
        GROUP BY 1, 2, 3, 4
    """).df()
    con.unregister("np_sel")
    return nx








############################################################
# skill_test
############################################################
#
# H1 (rest) and H2 (up/down): the next-period pooled ROI of
# the frozen top 1,000 wallets and of the frozen top 1,000
# entities' members, with the paired cluster-bootstrap CI of
# the difference (entity − wallet) and its Bonferroni-level
# bound — at K_MAIN (the registered test) and every K of KS
# (reported only); plus, reported only, the wallet ranking
# with its wallets' 07-01 entity siblings added and the
# per-month split.
#
# Used by:
#   - main (below)
############################################################

def skill_test(con, sel, lo, hi, res, k_total):
    sib = {}
    for K in KS:
        ent = pd.read_parquet(f"{TEST_INPUTS}/entities_K{K}_0701.parquet")
        for uni in (UNI["rest"], UNI["updown"]):
            w = sel[(sel.K == K) & (sel.uni == uni) & (sel.ranking == "wallet")].wid.unique()
            sib[(K, uni)] = np.union1d(w, ent[ent.ent.isin(ent[ent.wid.isin(w)].ent)].wid.to_numpy(np.uint64))
    nx = next_period(con, np.concatenate([sel.wid.to_numpy(np.uint64)] + list(sib.values())), lo, hi, res)
    rows, months = [], []
    for K in KS:
        for uni, hyp in ((UNI["rest"], "H1"), (UNI["updown"], "H2")):
            s = sel[(sel.K == K) & (sel.uni == uni)]
            groups = {"wallet": s[s.ranking == "wallet"].wid.unique(), "entity": s[s.ranking == "entity"].wid.unique()}
            nu = nx[nx.uni == uni]
            g, diff = group_roi_boot(nu, groups, n_boot=4000)
            _, strict = group_roi_boot(nu, groups, n_boot=4000, alpha=ALPHA / k_total)
            for _, r in g.iterrows():
                rows.append({"hypothesis": hyp, "K": K, "uni": uni, **r.to_dict()})
            rows.append({"hypothesis": hyp, "K": K, "uni": uni, "group": "entity − wallet", "roi": diff["roi_diff"],
                         "roi_lo": diff["lo"], "roi_hi": diff["hi"], "lo_strict": strict["lo"],
                         "passes": bool(K == K_MAIN and diff["lo"] > 0),
                         "survives_bonferroni": bool(K == K_MAIN and strict["lo"] > 0)})


            # STEP 1: reported only — the wallet ranking with its
            # wallets' entity siblings added, and the months
            # ===================================================
            gs, ds = group_roi_boot(nu, {"wallet": groups["wallet"], "wallet + siblings": sib[(K, uni)]}, n_boot=1000)
            rows.append({"hypothesis": hyp, "K": K, "uni": uni, **gs.iloc[1].to_dict(), "reported_only": True})
            for month, gm in nu.groupby("month"):
                gm_rows, gm_diff = group_roi_boot(gm, groups, n_boot=1000)
                months.append({"hypothesis": hyp, "K": K, "uni": uni, "month": month,
                               "roi_wallet": gm_rows.roi.iloc[0], "roi_entity": gm_rows.roi.iloc[1],
                               "diff": gm_diff["roi_diff"], "lo": gm_diff["lo"], "hi": gm_diff["hi"]})
    return pd.DataFrame(rows), pd.DataFrame(months)








############################################################
# load_signals
############################################################
#
# The window's probes of the two fresh-wallet families
# (insiders_v2's frame, the same loose cut as 06_design),
# markets resolved by `res`, with insiders_v2's derived
# inputs; the follow economics at each bet month's own fee
# schedule (live) and at the design schedule (sensitivity).
#
# Used by:
#   - main (below)
############################################################

def load_signals(con, fees, lo, hi, res):
    df = con.execute(f"""
        SELECT * FROM read_parquet('{INS_PROBES_V2}')
        WHERE epoch >= {lo} AND epoch < {hi} AND payoff IS NOT NULL AND res_epoch IS NOT NULL AND res_epoch <= {res}
          AND ((kind IN ('ep1k', 'ep5k') AND q_own <= 0.2 AND prior <= 2) OR (kind = 'taker' AND age = 0 AND usd >= 1000))
    """).df()
    df = derive(df).reset_index(drop=True)
    df["qid"] = np.arange(len(df))
    df["fee_period"] = pd.to_datetime(df.epoch, unit="s").dt.strftime("%Y-%m")
    return follow_frame(df, fees), follow_frame(df.assign(fee_period="design"), fees)








############################################################
# rules_test
############################################################
#
# The registered follow rules: entity status of every probe
# at its own time (links before t, hub cut K_MAIN; members'
# skill frozen at 07-01 — units known before 07-01 scored
# with the frozen 07-01 pool; computed even with no rule
# registered, for the status mix), then each rule's bets →
# insiders_v2's follow_stats + the floored CI, the
# Bonferroni-level bootstrap bound, the category × day CI,
# the verdict; plus the reported variants (design fees, per
# month).
#
# Used by:
#   - main (below)
############################################################

def rules_test(con, live, design_fee, wallets, hi, k_total):
    pool = pd.read_parquet(f"{TEST_INPUTS}/pool_s2.parquet")
    g = LinkGraph(load_edges(con, LINKS_MAIN, until=hi), wallets.wid.to_numpy(np.uint64), K_MAIN)
    st = statuses(con, live[["qid", "wid"]].assign(t=live.epoch.to_numpy(np.int64)), g, wallets, 2, pool)
    cols = [c for c in st.columns if c not in ("wid", "t")]
    live = live.merge(st[cols], on="qid")
    design_fee = design_fee.merge(st[cols], on="qid")
    d0 = DELAYS[0]
    rows, months = [], []
    for rid, family, p, status, tau in RULES:
        mask = lambda d: rule_mask(d, family, p) & status_mask(d, status, tau)
        bets = first_bets(live[mask(live)])
        row = {"id": rid, "family": family, "params": str(p), "status": status, "tau": tau,
               **cell_row(bets, n_boot=4000)}
        ok = bets[bets[f"ret_{d0}"].notna()]
        if len(ok) >= 2:
            row["lo_strict"] = cluster_bootstrap(ok[f"ret_{d0}"], np.ones(len(ok)), ok.eid, n_boot=4000,
                                                 alpha=ALPHA / k_total)[1]
            row["lo_day"], row["hi_day"] = cluster_bootstrap(ok[f"ret_{d0}"], np.ones(len(ok)), ok.eid_day,
                                                             n_boot=4000)[1:]
        row["ret_design_fee"] = first_bets(design_fee[mask(design_fee)])[f"ret_{d0}"].mean()
        row["passes"] = bool(row.get(f"lo_{d0}", -1) > 0 and row.get("lo_floor", -1) > 0
                             and row.get("events_filled", 0) >= MIN_EVENTS)
        row["survives_bonferroni"] = bool(row["passes"] and row.get("lo_strict", -1) > 0)
        rows.append(row)
        bets = bets.assign(month=pd.to_datetime(bets.epoch, unit="s").dt.strftime("%Y-%m"))
        for month, gm in bets.groupby("month"):
            months.append({"id": rid, "month": month, **cell_row(gm, n_boot=1000)})
    return pd.DataFrame(rows), pd.DataFrame(months), live








############################################################
# status_mask
############################################################
#
# A registered rule's entity-status filter on a probe frame
# with statuses' columns: 'a' / 'b' at skill bar τ, 'c'
# (unlinked), 'linked', 'history', or 'all'.
#
# Used by:
#   - rules_test (above)
############################################################

def status_mask(d, status, tau):
    if status == "all":
        return pd.Series(True, index=d.index)
    if status in ("a", "b"):
        return d[f"status_{tau:g}"] == status
    if status == "c":
        return ~d.linked
    return d[status].astype(bool)








############################################################
# main
############################################################
#
# The one run: inputs checked → H1 / H2 → the follow rules
# → the per-signal statuses of the window (descriptive) →
# results/test_*.csv.
#
# Used by:
#   - run by hand, ONCE (header)
############################################################

def main():
    if not DRYRUN and os.environ.get("FLOWS_TOUCH_TEST") != "1":
        sys.exit("07_test.py touches the test period: run it once, with FLOWS_TOUCH_TEST=1")
    if not RULES and not DRYRUN:
        log("no follow rule is registered: the test is H1 / H2 only")
    lo, hi, res = window()
    con = study_connect()
    frozen = check_inputs(con, hi)
    log(f"window {pd.Timestamp(lo, unit='s')} → {pd.Timestamp(hi, unit='s')}, resolved by "
        f"{pd.Timestamp(res, unit='s')}; inputs frozen {frozen['frozen_at']}")
    k_total = len(RULES) + 2


    # STEP 1: H1 / H2 — entity- vs wallet-level skill selection
    # =========================================================
    sel = pd.read_parquet(f"{TEST_INPUTS}/selection.parquet")
    skill, skill_months = skill_test(con, sel, lo, hi, res, k_total)
    save(skill, "test_skill")
    save(skill_months, "test_skill_by_month")


    # STEP 2: the registered follow rules
    # ===================================
    wallets = load_wallets(con)
    live, design_fee = load_signals(con, load_fees(), lo, hi, res)
    log(f"{len(live):,} probes in the window")
    res_rules, months, live = rules_test(con, live, design_fee, wallets, hi, k_total)
    if RULES:
        save(res_rules, "test_rules")
        save(months, "test_rules_by_month")


    # STEP 3: the window's fresh-wallet probes by status —
    # descriptive, no pass claim
    # ====================================================
    mix = live.assign(fresh_wallet=live.fresh | (live.age == 0))
    save(mix.groupby(["kind", "fresh_wallet", "linked", "history"]).agg(
        probes=("qid", "size"), win=("payoff", "mean"), entry=(f"q_ask_{DELAYS[0]}", "mean"),
        ret=(f"ret_{DELAYS[0]}", "mean")).reset_index(), "test_status_mix")








if __name__ == "__main__":
    main()
