############################################################
#  [*] 06_design — the design analysis (2026-04-28 → 06-30)
#      and the frozen inputs of the one test
#
#  Everything here reads design data only: fills before
#  2026-07-01, flows before 07-01, outcomes of markets
#  resolved by 07-10 16:00. Four questions:
#
#  A. Entity- vs wallet-level skill. The production t-score
#     (flows_common.skill_scores) of every wallet, and of
#     every entity with its members' units pooled per
#     cluster (links as of the snapshot), at 06-01 and 07-01:
#     score distributions, eligibility, top-1,000 overlap.
#     Out of sample within the design period: the top 1,000
#     of each ranking as of 06-01, judged on the June fills
#     (net of fees) of markets resolved by 07-10 — pooled
#     ROI with a cluster bootstrap, paired for the
#     difference (entity − wallet); and, as the test reports
#     it too, the wallet ranking with its wallets' entity
#     siblings added.
#  B. Fresh wallets. At the first fill of every wallet new
#     in the design period: is it linked (links as of that
#     moment), does its entity have history (a member whose
#     first fill is > 7 days older), is the entity scoreable
#     or skilled (its OTHER members' units pooled, skill
#     frozen at the V2 switch — the design analogue of the
#     test's 07-01 freeze)?
#  C. The insiders_v2 fresh-wallet signal families — F1
#     fresh longshot (its R1) and F3 first-fill whale (its
#     R3), every variant of its grid — split by entity status
#     at signal time: (a) linked to a skilled entity, (b)
#     linked to another entity, (c) unlinked; at the hub cut
#     K and the skill bar τ of the scan. Follow economics
#     exactly as insiders_v2 (insiders_common.follow_frame:
#     one $1 bet per market × token at the first flag, entry
#     = buy-side maker VWAP of [t + 30 s, t + 630 s), the
#     measured taker fee on top, held to resolution), plus
#     the floored-variance CI. C2, descriptive: how the
#     wallets behind insiders_v2's R1 / R3 bets were funded
#     (first inflow kind, lead, size against the bet).
#  D. Candidates and the frozen test inputs: the selection
#     rule below picks at most one entity-split rule per
#     family; the test's skill selections (top 1,000 wallets
#     and entities as of 07-01, with members), the 07-01
#     entity maps and the 07-01 variance pool the test's
#     signal statuses score members with (on 05_units'
#     units known before 07-01) are written to
#     cache/test_inputs/ — the test only measures them.
#
#  Selection of candidates (D). A cell — variant × status
#  (a / b at τ, linked, history, c) at K_MAIN — is
#  registrable only if, in design:
#
#    1. ≥ 50 filled bets and ≥ 30 events with one;
#    2. it is a real split: at most 80% of the unsplit
#       variant's bets (an "unlinked" cell that is ~all of
#       the variant is insiders_v2's own rule again, whose
#       test result is already published);
#    3. its mean net return at +30 s is > 0 and above the
#       unsplit variant's.
#
#  Per family the registrable cell with the highest
#  floored lower bound is registered; a family with none
#  registers nothing. (Written before the full-design run;
#  the first version, without 2, was seen on a 10-day debug
#  run where "unlinked" held 99% of every variant.)
#
#    results/design_*.csv, cache/test_inputs/*.parquet
#
#    python3 /research/flows_v2/06_design.py
############################################################


import json
import os

import numpy as np
import pandas as pd

from flows_common import (
    study_connect, log, save, LinkGraph, holder_stats, skill_scores, group_roi_boot, load_edges, load_wallets,
    statuses, cell_row, CACHE, EVENTS_GLOB, INS_PROBES_V2, DESIGN_START, DESIGN_END, DESIGN_RES_EDGE, K_MAIN, KS,
    LINKS_MAIN, LINK_MIN_USD, MIN_UNITS, TAUS, UNI,
)
from insiders_common import derive, rule_mask, first_bets, follow_frame, load_fees

TEST_INPUTS = f"{CACHE}/test_inputs"
NEXT_DESIGN_PATH = f"{CACHE}/next_design.parquet"

# the top of each ranking that is compared
TOP_N = 1000

# the insiders_v2 grid of the two fresh-wallet families
# (its 06_design.build_grid), unchanged
FAMILIES = (
    [("F1", {"kind": kind, "qmax": qmax}) for kind in ("ep1k", "ep5k") for qmax in (0.20, 0.10)]
    + [("F3", {"zmin": zmin, "qmax": qmax}) for zmin in (1000, 5000, 20000) for qmax in (0.35, 0.9)]
)

# the floors of a registrable cell, and the largest share of
# its variant's bets a split may keep (header)
MIN_BETS = 50
MIN_EVENTS = 30
MAX_SHARE = 0.80








############################################################
# scores_at
############################################################
#
# Wallet- and entity-level skill at snapshot k under the
# entity map K<K>_<tag> (04_entities), from the snapshot's
# wallet-level statistics: the scored holder frames, their
# variance pools, and the map.
#
# Used by:
#   - part_a, part_d (below)
############################################################

def scores_at(con, k, tag, K, wallet_stats):
    ent = pd.read_parquet(f"{CACHE}/entities/K{K}_{tag}.parquet")
    wsc, wpool = skill_scores(wallet_stats)
    esc, epool = skill_scores(holder_stats(con, k, ent, wallet_stats))
    return wsc, wpool, esc, epool, ent








############################################################
# top_members
############################################################
#
# The wallets behind the top `n` holders of a universe: a
# wallet holder is itself, an entity holder (multi) all its
# members of the map — never by id alone: an entity's id is
# one of its members' wids. Returns (holders frame with rank
# and multi, the member wids).
#
# Used by:
#   - part_a, part_d (below)
############################################################

def top_members(sc, ent, uni, n=TOP_N):
    top = sc[(sc.uni == uni) & sc.score.notna()].nlargest(n, "score").reset_index(drop=True)
    top["rank"] = np.arange(1, len(top) + 1)
    if "multi" not in top:
        top["multi"] = False
    multi = ent[ent.ent.isin(top.holder[top.multi])]
    single = top.holder[~top.multi]
    return top, np.unique(np.concatenate([multi.wid.to_numpy(np.uint64), single.to_numpy(np.uint64)]))








############################################################
# part_a
############################################################
#
# A. Entity- vs wallet-level skill: score distributions and
# eligibility at 06-01 and 07-01, the top-1,000 composition,
# and the June out-of-sample comparison of the 06-01
# rankings (per K, both universes).
#
# Used by:
#   - main (below)
############################################################

def part_a(con):
    dist, comp, nxt = [], [], []
    nx_all = pd.read_parquet(NEXT_DESIGN_PATH)
    ws = {k: holder_stats(con, k) for k in (1, 2)}
    for K in KS:
        for k, tag in ((1, "0601"), (2, "0701")):
            wsc, _, esc, _, ent = scores_at(con, k, tag, K, ws[k])


            # STEP 1: distributions — all holders, and the wallets
            # of multi-wallet entities at both levels
            # ====================================================
            for level, sc in (("wallet", wsc), ("entity", esc)):
                for uni, g in sc.groupby("uni"):
                    s = g.score.dropna()
                    dist.append({"K": K, "as_of": tag, "level": level, "uni": uni, "holders": len(g),
                                 "multi_holders": int(g.get("multi", pd.Series(False, index=g.index)).sum()),
                                 "eligible": len(s), "t_ge_2": int((s >= 2).sum()),
                                 **{f"q{int(q * 100)}": s.quantile(q) for q in (0.5, 0.9, 0.99)}})
            m = ent.merge(wsc[["holder", "uni", "score", "n"]].rename(columns={"holder": "wid"}), on="wid", how="left")
            m = m.merge(esc[["holder", "uni", "score", "n"]].rename(columns={"holder": "ent", "score": "e_score",
                                                                            "n": "e_n"}), on=["ent", "uni"], how="left")
            for uni, g in m.dropna(subset=["uni"]).groupby("uni"):
                comp.append({"K": K, "as_of": tag, "uni": uni, "member_wallets": int(g.wid.nunique()),
                             "wallet_eligible": int(g.score.notna().sum()), "entity_eligible": int(g.e_score.notna().sum()),
                             "only_entity_eligible": int((g.score.isna() & g.e_score.notna()).sum()),
                             "wallet_t_ge_2": int((g.score >= 2).sum()), "entity_t_ge_2": int((g.e_score >= 2).sum()),
                             "rank_corr": g[["score", "e_score"]].corr(method="spearman").iloc[0, 1]})


            # STEP 2: the top-1,000 composition and the June
            # out-of-sample comparison of the 06-01 rankings
            # ==============================================
            hubs = pd.read_parquet(f"{CACHE}/entities/hubs_K{K}_{tag}.parquet").wid.to_numpy(np.uint64)
            for uni in (UNI["rest"], UNI["updown"]):
                wtop, wmem = top_members(wsc, ent, uni)
                etop, emem = top_members(esc, ent, uni)
                row = {"K": K, "as_of": tag, "uni": uni, "wallet_top_in_multi": int(np.isin(wtop.holder, ent.wid).sum()),
                       "entity_top_multi": int(etop.multi.sum()), "entity_top_wallets": len(emem),
                       "wallet_top_wallets": len(wmem), "overlap_wallets": int(np.isin(wmem, emem).sum()),
                       "wallet_top_hubs": int(np.isin(wtop.holder.to_numpy(np.uint64), hubs).sum())}
                if k == 1:
                    nx = nx_all[nx_all.uni == uni]
                    groups, diff = group_roi_boot(nx, {"wallet": wmem, "entity": emem})
                    for _, g in groups.iterrows():
                        nxt.append({"K": K, "uni": uni, **g.to_dict()})
                    nxt.append({"K": K, "uni": uni, "group": "entity − wallet", **diff})
                    sib = np.union1d(wmem, ent[ent.ent.isin(ent[ent.wid.isin(wmem)].ent)].wid.to_numpy(np.uint64))
                    gs, _ = group_roi_boot(nx, {"wallet": wmem, "wallet + siblings": sib}, n_boot=1000)
                    nxt.append({"K": K, "uni": uni, **gs.iloc[1].to_dict()})
                comp.append(row)
            log(f"part A: K={K} {tag} done")
    save(pd.DataFrame(dist), "design_skill_dist")
    save(pd.DataFrame(comp), "design_skill_composition")
    save(pd.DataFrame(nxt), "design_skill_next")








############################################################
# design_graph
############################################################
#
# The design-period link graph under hub cut K: the main
# link set, links before 07-01 only.
#
# Used by:
#   - part_b, part_c (below)
############################################################

def design_graph(con, wallets, K):
    return LinkGraph(load_edges(con, LINKS_MAIN, until=DESIGN_END), wallets.wid.to_numpy(np.uint64), K)








############################################################
# part_b
############################################################
#
# B. Fresh wallets: at the first fill of every wallet new in
# the design period, its entity status (statuses) per K —
# linked, with history, with a scoreable entity (members'
# pooled units ≥ MIN_UNITS) and a skilled one (≥ τ), skill
# frozen at the V2 switch (snapshot 0); overall and by
# month of the first fill.
#
# Used by:
#   - main (below)
############################################################

def part_b(con, wallets, pool0):
    new = wallets[(wallets.first_epoch >= DESIGN_START) & (wallets.first_epoch < DESIGN_END)].reset_index(drop=True)
    queries = pd.DataFrame({"qid": np.arange(len(new)), "wid": new.wid.to_numpy(np.uint64),
                            "t": new.first_epoch.to_numpy(np.int64)})
    rows = []
    for K in KS:
        st = statuses(con, queries, design_graph(con, wallets, K), wallets, 0, pool0)
        st["month"] = pd.to_datetime(st.t, unit="s").dt.strftime("%Y-%m")
        for month, g in [("all", st)] + list(st.groupby("month")):
            row = {"K": K, "month": month, "new_wallets": len(g), "linked": g.linked.mean(),
                   "members_p50_linked": g.n_members[g.linked].median(), "history": g.history.mean(),
                   "scoreable": (g.m_n >= MIN_UNITS).mean()}
            for tau in TAUS:
                row[f"skilled_{tau:g}"] = (g[f"status_{tau:g}"] == "a").mean()
            rows.append(row)
        log(f"part B: K={K} done")
    save(pd.DataFrame(rows), "design_fresh")








############################################################
# load_signals
############################################################
#
# The design-period probes of the two fresh-wallet families
# (insiders_v2's probe frame, its loosest cuts of F1 and
# F3): signal time in [the switch, 07-01), market resolved
# by 07-10 16:00, with insiders_v2's derived inputs and the
# follow economics at its 'design' fee schedule (the
# May–June months).
#
# Used by:
#   - part_c (below)
############################################################

def load_signals(con, fees):
    df = con.execute(f"""
        SELECT * FROM read_parquet('{INS_PROBES_V2}')
        WHERE epoch >= {DESIGN_START} AND epoch < {DESIGN_END} AND payoff IS NOT NULL
          AND res_epoch IS NOT NULL AND res_epoch <= {DESIGN_RES_EDGE}
          AND ((kind IN ('ep1k', 'ep5k') AND q_own <= 0.2 AND prior <= 2) OR (kind = 'taker' AND age = 0 AND usd >= 1000))
    """).df()
    df = derive(df)
    df["fee_period"] = "design"
    df = follow_frame(df, fees).reset_index(drop=True)
    df["qid"] = np.arange(len(df))
    return df








############################################################
# part_c
############################################################
#
# C. The fresh-wallet families split by entity status at
# signal time: per K, family variant and τ — the unsplit
# rule, then the rule restricted to each status (the status
# filter applies BEFORE the first-flag-per-market rule, so a
# split rule is a rule of its own).
#
# Used by:
#   - main (below)
############################################################

def part_c(con, wallets, pool0, fees):
    df = load_signals(con, fees)
    log(f"part C: {len(df):,} design probes")
    rows = []
    for K in KS:
        st = statuses(con, df[["qid", "wid"]].assign(t=df.epoch.to_numpy(np.int64)), design_graph(con, wallets, K),
                      wallets, 0, pool0)
        d = df.merge(st.drop(columns=["wid", "t"]), on="qid")
        for family, p in FAMILIES:
            m = rule_mask(d, family, p)
            name = f"{family}: " + " ".join(f"{k}={v}" for k, v in p.items())
            rows.append({"K": K, "variant": name, "family": family, "status": "all", "tau": np.nan,
                         **cell_row(first_bets(d[m]))})
            rows.append({"K": K, "variant": name, "family": family, "status": "c", "tau": np.nan,
                         **cell_row(first_bets(d[m & ~d.linked]))})
            rows.append({"K": K, "variant": name, "family": family, "status": "linked", "tau": np.nan,
                         **cell_row(first_bets(d[m & d.linked]))})
            rows.append({"K": K, "variant": name, "family": family, "status": "history", "tau": np.nan,
                         **cell_row(first_bets(d[m & d.history]))})
            for tau in TAUS:
                for s in ("a", "b"):
                    rows.append({"K": K, "variant": name, "family": family, "status": s, "tau": tau,
                                 **cell_row(first_bets(d[m & (d[f"status_{tau:g}"] == s)]))})
        log(f"part C: K={K} done")
    cells = pd.DataFrame(rows)
    save(cells, "design_signals", show=40)
    return cells








############################################################
# signal_funding
############################################################
#
# C2 (descriptive, never registrable): how the wallets
# behind the fresh-wallet signals were funded. Per first
# bet of insiders_v2's R1 (F1 ep1k ≤ 20c) and R3 (F3 ≥ $20k
# ≤ 90c) variants: the wallet's first inflow before the
# signal — a deposit (classic self-wrap / own route = a
# per-user deposit address / shared route), a plain or a
# relayed pUSD transfer in, USDC in — its lead and its size
# against the bet, and the follow return by funding kind.
#
# Used by:
#   - main (below)
############################################################

def signal_funding(con, fees):
    df = load_signals(con, fees)
    rows = []
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE inflow AS
        WITH fan AS (SELECT route, count(DISTINCT wallet) AS n FROM read_parquet('{EVENTS_GLOB['deposits']}')
                     WHERE route IS NOT NULL AND route <> wallet AND ts < {DESIGN_END} GROUP BY 1)
        SELECT hash(d.wallet) AS wid, d.ts, d.amount,
               CASE WHEN d.route = d.wallet THEN 'deposit: self-wrap' WHEN f.n = 1 THEN 'deposit: own route'
                    WHEN f.n > 1 THEN 'deposit: shared route' ELSE 'deposit: no route' END AS kind
        FROM read_parquet('{EVENTS_GLOB['deposits']}') d LEFT JOIN fan f USING (route) WHERE d.ts < {DESIGN_END}
        UNION ALL
        SELECT hash(dst), ts, amount, CASE WHEN relayed THEN 'pUSD in: relayed' ELSE 'pUSD in: plain' END
        FROM read_parquet('{EVENTS_GLOB['peers']}') WHERE dst_wallet AND ts < {DESIGN_END} AND amount >= {LINK_MIN_USD}
        UNION ALL
        SELECT hash(wallet), ts, amount, 'USDC in' FROM read_parquet('{EVENTS_GLOB['wallet_usdc']}')
        WHERE inflow AND ts < {DESIGN_END} AND amount >= {LINK_MIN_USD}
    """)
    for name, family, p in (("R1", "F1", {"kind": "ep1k", "qmax": 0.20}), ("R3", "F3", {"zmin": 20000, "qmax": 0.9}),
                            ("F3 ≥ $1k ≤ 90c", "F3", {"zmin": 1000, "qmax": 0.9})):
        bets = first_bets(df[rule_mask(df, family, p)])
        con.register("sf_b", bets[["qid", "wid", "epoch", "usd"]])
        f = con.execute("""
            SELECT b.qid, arg_min(i.kind, i.ts) AS fund_kind, min(i.ts) AS t1, arg_min(i.amount, i.ts) AS amount1,
                   sum(i.amount) FILTER (WHERE i.ts > b.epoch - 86400) AS in_24h
            FROM sf_b b JOIN inflow i ON i.wid = b.wid AND i.ts < b.epoch
            GROUP BY 1
        """).df()
        con.unregister("sf_b")
        x = bets.merge(f, on="qid", how="left")
        x["fund_kind"] = x.fund_kind.fillna("no inflow seen")
        x["lead_h"] = (x.epoch - x.t1) / 3600
        for kind, g in [("all", x)] + list(x.groupby("fund_kind")):
            ok = g[g.ret_30.notna()]
            rows.append({"rule": name, "first_funding": kind, "bets": len(g), "share": len(g) / len(x),
                         "lead_h_p50": g.lead_h.median(), "first_amount_p50": g.amount1.median(),
                         "bet_over_24h_inflow_p50": (g.usd / g.in_24h).median(), "filled": len(ok),
                         "win_rate": (ok.payoff == 1).mean() if len(ok) else np.nan,
                         "ret_30": ok.ret_30.mean() if len(ok) else np.nan})
    con.execute("DROP TABLE inflow")
    save(pd.DataFrame(rows), "design_signal_funding")








############################################################
# part_d
############################################################
#
# D. The candidates (header rule, at K_MAIN) and the frozen
# test inputs: per K ∈ KS and universe, the top 1,000
# wallets and the top 1,000 entities as of 07-01 with their
# member wallets (cache/test_inputs/selection.parquet), the
# 07-01 entity maps (entities_K<K>_0701.parquet) and the
# 07-01 entity-level variance pool the test's signal
# statuses score members with (pool_s2.parquet).
#
# Used by:
#   - main (below)
############################################################

def part_d(con, cells):
    os.makedirs(TEST_INPUTS, exist_ok=True)


    # STEP 1: the candidates (header rule)
    # ====================================
    main = cells[cells.K == K_MAIN]
    whole = main[main.status == "all"].set_index("variant")
    split = main[main.status != "all"].copy()
    split["share_of_variant"] = split.bets / whole.bets.reindex(split.variant).to_numpy()
    split["ret_variant"] = whole.ret_30.reindex(split.variant).to_numpy()
    split["registrable"] = ((split.filled >= MIN_BETS) & (split.events_filled >= MIN_EVENTS)
                            & (split.share_of_variant <= MAX_SHARE) & (split.ret_30 > 0)
                            & (split.ret_30 > split.ret_variant))
    save(split.sort_values(["family", "registrable", "lo_floor"], ascending=[True, False, False]), "design_cells_screen",
         echo=False)
    picks = [g.sort_values("lo_floor", ascending=False).iloc[0].to_dict()
             for _, g in split[split.registrable].groupby("family")]
    near = split[(split.filled >= 10)].sort_values("filled", ascending=False).groupby("family").head(5)
    save(pd.DataFrame(picks) if picks else near.assign(note="no registrable cell — the largest split cells shown"),
         "design_candidates")


    # STEP 2: the frozen skill selections as of 07-01
    # ===============================================
    rows = []
    ws2 = holder_stats(con, 2)
    for K in KS:
        wsc, _, esc, epool, ent = scores_at(con, 2, "0701", K, ws2)
        for uni in (UNI["rest"], UNI["updown"]):
            for ranking, sc in (("wallet", wsc), ("entity", esc)):
                top, _ = top_members(sc, ent, uni)
                single = top[~top.multi][["holder", "rank", "score", "n"]].assign(wid=lambda d: d.holder)
                multi = top[top.multi][["holder", "rank", "score", "n"]].merge(
                    ent[["ent", "wid"]], left_on="holder", right_on="ent").drop(columns="ent")
                mem = pd.concat([single, multi], ignore_index=True)
                mem["wid"] = mem.wid.astype(np.uint64)
                rows.append(mem.assign(K=K, uni=uni, ranking=ranking))
        ent.to_parquet(f"{TEST_INPUTS}/entities_K{K}_0701.parquet", index=False)
        if K == K_MAIN:
            epool.to_parquet(f"{TEST_INPUTS}/pool_s2.parquet", index=False)
    sel = pd.concat(rows, ignore_index=True)
    sel.to_parquet(f"{TEST_INPUTS}/selection.parquet", index=False)
    save(sel.groupby(["K", "uni", "ranking"]).agg(holders=("holder", "nunique"), wallets=("wid", "nunique"),
                                                  score_min=("score", "min"), score_max=("score", "max")).reset_index(),
         "design_test_selection")
    with open(f"{TEST_INPUTS}/frozen.json", "w") as f:
        json.dump({"frozen_at": pd.Timestamp.now(tz="UTC").isoformat(), "K_MAIN": K_MAIN, "KS": list(KS),
                   "top_n": TOP_N, "rows": int(len(sel))}, f, indent=2)








############################################################
# main
############################################################
#
# A → B → C (with C2, the signals' funding) → D (header).
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()
    wallets = load_wallets(con)
    fees = load_fees()
    _, pool0 = skill_scores(holder_stats(con, 0))
    part_a(con)
    part_b(con, wallets, pool0)
    cells = part_c(con, wallets, pool0, fees)
    signal_funding(con, fees)
    part_d(con, cells)








if __name__ == "__main__":
    main()
