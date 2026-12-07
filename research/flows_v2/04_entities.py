############################################################
#  [*] 04_entities — from money links to traders
#
#  Wallets are linked when the money says they belong
#  together (02_flows' event tables):
#
#    peer    one sent pUSD to the other (a plain transfer),
#            or both did with the same outside address
#    route   both were funded through the same deposit route
#            (most routes are per-user deposit addresses)
#    payer   both were funded by the same payer: visible in
#            the deposit transaction behind a router, or the
#            sender of USDC.e / USDC into the wallet (the
#            classic path, which the wallet wraps itself)
#
#  and, as sensitivities only, cashout (withdrawals or USDC
#  sent out to the same address) and relayed (relay-fee pUSD
#  transfers — payments to services, 02_flows); a movement
#  under $1 never links (dust is sprayed at wallets by the
#  hundred thousand). cache/
#  edges.parquet holds one row per address pair (a < b,
#  address hashes) with the first time each link type joined
#  it (s1 peer, s2 route, s4 payer, s8 cashout, s16
#  relayed). Entities are the connected components with
#  hubs cut out (flows_common.LinkGraph: an address with
#  more than K distinct linked addresses at time t is a hub
#  at t and carries no link), built as of a time T from
#  links before T only.
#
#  Tables (results/):
#
#    entities_k_scan    per K and link set, the entities as
#                       of 07-01 (design flows): multi-wallet
#                       entities, wallets in them, the
#                       largest, size quantiles — K_MAIN is
#                       checked on it (the rule is in
#                       flows_common: 10 unless the graph
#                       percolates there)
#    entities_sizes     size distribution at K_MAIN, as of
#                       06-01, 07-01 and the latest flows
#    entities_shares    share of wallets, V2 volume and V2
#                       PnL (design fills) in multi-wallet
#                       entities, by size class
#    entities_selftrade V2 maker volume whose taker is in the
#                       maker's entity (as of 07-01), by
#                       category and K
#    entities_vs_makers makers_v2's related-wallet heuristics
#                       (siblings = first fills < 60 s apart;
#                       reciprocal maker/taker pairs in a
#                       market-hour) against funding entities:
#                       precision and recall on V2 maker–taker
#                       pairs, 1-in-8 market sample, design
#
#  Entity maps (cache/entities/K<K>_<date>.parquet: wid, ent,
#  size) for 06_design: K ∈ KS at 06-01 and 07-01, and the
#  trading wallets that are hubs then (hubs_K<K>_<date>:
#  more than K linked addresses — no entity can hold them).
#
#    python3 /research/flows_v2/04_entities.py
############################################################


import os

import numpy as np
import pandas as pd

from flows_common import (
    study_connect, log, save, LinkGraph, build_edges, load_edges, load_wallets, EDGES_PATH, MARKETS_PATH,
    CACHE, DESIGN_START, DESIGN_MID, DESIGN_END, KS, K_SCAN, K_MAIN, LINKS_MAIN, LINK_BITS, PERCOLATION,
)

ENT_DIR = f"{CACHE}/entities"

# the link sets of the scan: the main set, each type alone,
# and the main set plus each sensitivity type
LINK_SETS = {
    "main": LINKS_MAIN,
    "peer": ("peer",), "route": ("route",), "payer": ("payer",),
    "main+cashout": LINKS_MAIN + ("cashout",), "main+relayed": LINKS_MAIN + ("relayed",),
}

# makers_v2's sibling window, and its market sample
SIBLING_S = 60
SAMPLE_MOD = 8








############################################################
# entity_summary
############################################################
#
# One row of the K scan: the multi-wallet entities of a
# wallet → entity frame (LinkGraph.wallet_entities), the
# wallets in them (all, and among `active` — the design-
# period V2 traders), the largest entity and the size
# quantiles.
#
# Used by:
#   - k_scan, main (below)
############################################################

def entity_summary(ent, active):
    sizes = ent.drop_duplicates("ent")["size"]
    if not len(sizes):
        return {"entities": 0, "wallets": 0}
    return {"entities": len(sizes), "wallets": int(sizes.sum()),
            "active_wallets": int(ent.wid.isin(active).sum()), "active_share": float(ent.wid.isin(active).sum() / len(active)),
            "largest": int(sizes.max()), "p50": float(sizes.median()), "p90": float(sizes.quantile(0.9)),
            "p99": float(sizes.quantile(0.99)), "size2": int((sizes == 2).sum()), "size3_5": int(sizes.between(3, 5).sum()),
            "size6_25": int(sizes.between(6, 25).sum()), "size26plus": int((sizes >= 26).sum()),
            "wallets_in_largest_share": float(sizes.max() / sizes.sum())}








############################################################
# k_scan
############################################################
#
# The hub cut and link-set scan on the design flows: per
# link set × K, the entities as of 07-01 from links before
# it (entity_summary), plus the hub count.
#
# Used by:
#   - main (below)
############################################################

def k_scan(con, wids, active):
    rows = []
    for name, links in LINK_SETS.items():
        edges = load_edges(con, links, until=DESIGN_END)
        for K in K_SCAN:
            g = LinkGraph(edges, wids, K)
            ent = g.wallet_entities(g.snapshot(DESIGN_END))
            hubs = int((g.h < DESIGN_END).sum())
            rows.append({"links": name, "K": K, "edges": len(edges), "hubs": hubs,
                         "hub_wallets": int((g.is_wallet & (g.h < DESIGN_END)).sum()), **entity_summary(ent, active)})
        log(f"k scan: {name} done ({len(edges):,} edges)")
    return pd.DataFrame(rows)








############################################################
# wallet_design_totals
############################################################
#
# Per wallet, its design-period V2 fills (05_units'
# wallet_design.parquet): turnover, maker turnover, fees,
# and the PnL (net of fees) of the fills in 0 / 1 markets
# resolved by 07-10 — what the shares table splits by
# entity class.
#
# Used by:
#   - main (below)
############################################################

def wallet_design_totals(con):
    return con.execute(f"SELECT * FROM read_parquet('{CACHE}/wallet_design.parquet')").df()








############################################################
# shares
############################################################
#
# Wallets, volume and PnL of the design-period V2 traders
# by entity class (singleton, 2, 3–5, 6–25, 26+ wallets) for
# one entity map.
#
# Used by:
#   - main (below)
############################################################

def shares(tot, ent, label):
    t = tot.merge(ent[["wid", "size"]], on="wid", how="left").fillna({"size": 1})
    t["cls"] = pd.cut(t["size"], [0, 1, 2, 5, 25, np.inf], labels=["1", "2", "3-5", "6-25", "26+"])
    g = t.groupby("cls", observed=False).agg(wallets=("wid", "size"), usd=("usd", "sum"), usd_mk=("usd_mk", "sum"),
                                             fee=("fee", "sum"), pnl=("pnl", "sum"), usd_res=("usd_res", "sum"),
                                             winners=("pnl", lambda x: (x > 0).sum()))
    g["wallet_share"] = g.wallets / g.wallets.sum()
    g["usd_share"] = g.usd / g.usd.sum()
    g["roi_res"] = g.pnl / g.usd_res
    g["maker_share"] = g.usd_mk / g.usd
    return g.reset_index().assign(map=label)








############################################################
# selftrade
############################################################
#
# The design period's V2 maker fills (each one maker fill
# against one taker, both on the tape) by category: total
# maker $, $ where maker and taker are the same address,
# and $ where they are different wallets of one entity under
# each entity map of `maps` (wid → ent per K).
#
# Used by:
#   - main (below)
############################################################

def selftrade(con, maps):
    wide = None
    for k, ent in maps.items():
        e = ent[["wid", "ent"]].rename(columns={"ent": f"ent_{k}"})
        wide = e if wide is None else wide.merge(e, on="wid", how="outer")
    con.register("st_ent", wide)
    same = ", ".join(
        f"sum(t.usd) FILTER (WHERE em.ent_{k} IS NOT NULL AND em.ent_{k} = et.ent_{k} AND t.address <> t.counterparty) "
        f"AS usd_same_{k}" for k in maps)
    df = con.execute(f"""
        SELECT m.category, count(*) AS fills, sum(t.usd) AS usd,
               sum(t.usd) FILTER (WHERE t.address = t.counterparty) AS usd_self_address, {same}
        FROM trades_v2 t
        JOIN read_parquet('{MARKETS_PATH}') m USING (condition_id)
        LEFT JOIN st_ent em ON em.wid = hash(t.address)
        LEFT JOIN st_ent et ON et.wid = hash(t.counterparty)
        WHERE t.role = 'maker' AND t.counterparty <> '' AND t.epoch >= {DESIGN_START} AND t.epoch < {DESIGN_END}
        GROUP BY 1 ORDER BY usd DESC
    """).df()
    con.unregister("st_ent")
    total = df.drop(columns="category").sum(numeric_only=True).to_frame().T.assign(category="all")
    df = pd.concat([df, total], ignore_index=True)
    for k in maps:
        df[f"share_same_{k}"] = df[f"usd_same_{k}"] / df.usd
    df["usd_self_address"] = df.usd_self_address.fillna(0)
    df["share_self_address"] = df.usd_self_address / df.usd
    return df








############################################################
# vs_makers
############################################################
#
# makers_v2's related-wallet heuristics against the funding
# entities, on the V2 maker–taker pairs of a 1-in-8 market
# sample (mid % SAMPLE_MOD = 0) in the design period, per
# (pair, market, hour):
#
#   sibling     the two wallets' first fills (anywhere) are
#               < SIBLING_S apart
#   reciprocal  each was the other's maker in that market-
#               hour
#   same_ent    one entity under the map
#
# precision(H) = $[H ∧ same_ent] / $[H], recall(H) = $[H ∧
# same_ent] / $[same_ent], also by pair counts. Neither side
# is ground truth: low precision may be independent bots or
# market makers trading each other, low recall money links
# that never show up as trades against each other.
#
# Used by:
#   - main (below)
############################################################

def vs_makers(con, maps, wallets):
    con.register("vm_w", wallets[["wid", "first_epoch"]])
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE pmh AS
        WITH f AS (
            SELECT hash(t.address) AS mw, hash(t.counterparty) AS tw, m.mid, t.epoch // 3600 AS hr, t.usd
            FROM trades_v2 t JOIN read_parquet('{MARKETS_PATH}') m USING (condition_id)
            WHERE t.role = 'maker' AND t.counterparty <> '' AND m.mid % {SAMPLE_MOD} = 0
              AND t.epoch >= {DESIGN_START} AND t.epoch < {DESIGN_END}
        )
        SELECT least(mw, tw) AS lo, greatest(mw, tw) AS hi, mid, hr, sum(usd) AS usd,
               bool_or(mw < tw) AND bool_or(mw > tw) AS reciprocal
        FROM f WHERE mw <> tw GROUP BY 1, 2, 3, 4
    """)
    rows = []
    for k, ent in maps.items():
        con.register("vm_e", ent[["wid", "ent"]])
        d = con.execute(f"""
            SELECT (abs(a.first_epoch - b.first_epoch) < {SIBLING_S}) AS sibling, p.reciprocal,
                   coalesce(ea.ent = eb.ent, false) AS same_ent, count(*) AS cells, count(DISTINCT (p.lo, p.hi)) AS pairs,
                   sum(p.usd) AS usd
            FROM pmh p
            LEFT JOIN vm_w a ON a.wid = p.lo LEFT JOIN vm_w b ON b.wid = p.hi
            LEFT JOIN vm_e ea ON ea.wid = p.lo LEFT JOIN vm_e eb ON eb.wid = p.hi
            GROUP BY ALL
        """).df()
        con.unregister("vm_e")
        tot_same = d[d.same_ent].usd.sum()
        tot_same_pairs = d[d.same_ent].pairs.sum()
        for name, m in (("sibling", d.sibling.fillna(False)), ("reciprocal", d.reciprocal),
                        ("either", d.sibling.fillna(False) | d.reciprocal)):
            hit = d[m]
            rows.append({"K": k, "heuristic": name, "usd_flagged": hit.usd.sum(),
                         "usd_flagged_same": hit[hit.same_ent].usd.sum(), "usd_same_ent": tot_same,
                         "precision_usd": hit[hit.same_ent].usd.sum() / hit.usd.sum() if hit.usd.sum() else np.nan,
                         "recall_usd": hit[hit.same_ent].usd.sum() / tot_same if tot_same else np.nan,
                         "pairs_flagged": int(hit.pairs.sum()), "pairs_same_ent": int(tot_same_pairs),
                         "precision_pairs": hit[hit.same_ent].pairs.sum() / hit.pairs.sum() if hit.pairs.sum() else np.nan,
                         "recall_pairs": hit[hit.same_ent].pairs.sum() / tot_same_pairs if tot_same_pairs else np.nan,
                         "usd_all": d.usd.sum()})
    con.unregister("vm_w")
    con.execute("DROP TABLE pmh")
    return pd.DataFrame(rows)








############################################################
# main
############################################################
#
# Edges → the K scan → the entity maps 06 reads → sizes,
# shares, self-trading and the makers_v2 comparison.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()
    os.makedirs(ENT_DIR, exist_ok=True)
    wallets = load_wallets(con)
    wids = wallets.wid.to_numpy(np.uint64)


    # STEP 1: the edge list
    # =====================
    log("edges")
    build_edges(con)
    summary = con.execute(f"""
        SELECT count(*) AS pairs, {", ".join(f"count(s{bit}) AS {name}" for name, bit in LINK_BITS.items())},
               max(greatest({", ".join(f"s{bit}" for bit in LINK_BITS.values())})) AS last_ts
        FROM read_parquet('{EDGES_PATH}')
    """).df()
    save(summary, "entities_edges")


    # STEP 2: the K scan on the design flows
    # ======================================
    tot = wallet_design_totals(con)
    active = tot.wid.to_numpy(np.uint64)
    scan = k_scan(con, wids, active)
    save(scan, "entities_k_scan")
    at10 = scan[(scan.links == "main") & (scan.K == 10)].iloc[0]
    percolates = bool(at10.wallets_in_largest_share > PERCOLATION or at10.largest > 1000)
    log(f"hub-cut rule: at K = 10 the largest entity holds {int(at10.largest):,} wallets "
        f"({at10.wallets_in_largest_share:.1%} of those in multi-wallet entities) → "
        f"{'percolates: K_MAIN must be 5' if percolates else 'no percolation: K_MAIN = 10'} (flows_common has {K_MAIN})")


    # STEP 3: the entity maps 06 reads — K ∈ KS at 06-01 and
    # 07-01 (links before each), main link set
    # ======================================================
    maps = {}
    edges_all = load_edges(con, LINKS_MAIN)
    for K in KS:
        g = LinkGraph(edges_all, wids, K)
        for T, tag in ((DESIGN_MID, "0601"), (DESIGN_END, "0701")):
            ent = g.wallet_entities(g.snapshot(T))
            ent.to_parquet(f"{ENT_DIR}/K{K}_{tag}.parquet", index=False)
            pd.DataFrame({"wid": g.ids[g.is_wallet & (g.h < T)]}).to_parquet(f"{ENT_DIR}/hubs_K{K}_{tag}.parquet",
                                                                           index=False)
            if tag == "0701":
                maps[K] = ent
        last = int(edges_all.s.max()) + 1
        ent_last = g.wallet_entities(g.snapshot(last))
        ent_last.to_parquet(f"{ENT_DIR}/K{K}_latest.parquet", index=False)
        log(f"K={K}: {ent.ent.nunique():,} entities with {len(ent):,} wallets at 07-01; "
            f"{ent_last.ent.nunique():,} / {len(ent_last):,} on all fetched flows")


    # STEP 4: sizes and the shares of wallets, volume, PnL
    # ====================================================
    rows = []
    for K in KS:
        for tag in ("0601", "0701", "latest"):
            ent = pd.read_parquet(f"{ENT_DIR}/K{K}_{tag}.parquet")
            rows.append({"K": K, "as_of": tag, **entity_summary(ent, active)})
    save(pd.DataFrame(rows), "entities_sizes")
    save(pd.concat([shares(tot, maps[K], f"K{K}_0701") for K in KS], ignore_index=True), "entities_shares")


    # STEP 5: self-trading — maker and taker in one entity
    # ====================================================
    log("self-trading pass over the design-period maker fills")
    save(selftrade(con, maps), "entities_selftrade")


    # STEP 6: makers_v2's heuristics vs funding entities
    # ==================================================
    log("makers_v2 heuristics vs funding entities (1-in-8 market sample)")
    save(vs_makers(con, maps, wallets), "entities_vs_makers")








if __name__ == "__main__":
    main()
