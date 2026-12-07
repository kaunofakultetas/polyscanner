############################################################
#  [*] 07_counterparty — who profits from whom
#
#  Nets resolved PnL between archetypes from the maker→taker
#  flows of 05_market_pass.py. Each maker fill there is
#  paired with the opposite-side takers of its (market,
#  second) — exact when there is one taker, pro-rata by
#  taker tokens otherwise — and the maker's resolved PnL on
#  the fill (cash + win1 * tok1, exact) is what its taker
#  loses. Outputs:
#
#    cp_flow_long.csv       — (grp, maker archetype, taker
#                             archetype): volume, maker PnL,
#                             the exact-pair subset
#    cp_matrix_<grp>.csv    — the maker × taker PnL matrix
#    cp_archetype_net.csv   — per archetype: PnL won as maker,
#                             as taker, net (event-bootstrap
#                             CI) and the exact-pair net
#
#  updown and the rest are never pooled (grp).
#
#    python3 /research/traders/07_counterparty.py
############################################################


import numpy as np
import pandas as pd

from traders_common import study_connect, save, cluster_bootstrap, CACHE

CP_DIR = f"{CACHE}/cp"








############################################################
# net_by_archetype
############################################################
#
# Per archetype and group: PnL won as maker from all takers,
# PnL won as taker from all makers, the net, and an
# event-bootstrap CI of the net; exact-pair version beside.
#
# Used by:
#   - main (below)
############################################################

def net_by_archetype(flows):
    rows = []
    for grp in ["other", "updown"]:
        g = flows[flows.grp == grp]
        for a in sorted(set(g.maker_arch) | set(g.taker_arch)):
            as_maker = g[g.maker_arch == a].groupby("eid").maker_pnl.sum()
            as_taker = -g[g.taker_arch == a].groupby("eid").maker_pnl.sum()
            net = as_maker.add(as_taker, fill_value=0)
            pt, lo, hi = cluster_bootstrap(net.to_numpy(), np.ones(len(net)), net.index.to_numpy(), n_boot=300)
            ex_m = g[g.maker_arch == a].maker_pnl_exact.sum()
            ex_t = -g[g.taker_arch == a].maker_pnl_exact.sum()
            rows.append({"grp": grp, "archetype": a,
                         "pnl_as_maker": as_maker.sum(), "pnl_as_taker": as_taker.sum(), "net": net.sum(),
                         "net_lo": lo * len(net), "net_hi": hi * len(net),
                         "maker_usd": g[g.maker_arch == a].usd.sum(), "taker_usd": g[g.taker_arch == a].usd.sum(),
                         "net_exact_pairs": ex_m + ex_t})
    return pd.DataFrame(rows)








############################################################
# main
############################################################
#
# The long flow table, the two matrices and the nets.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()
    flows = con.execute(f"""
        SELECT grp, maker_arch, taker_arch, eid, sum(usd) AS usd, sum(maker_pnl) AS maker_pnl,
               coalesce(sum(usd_exact), 0) AS usd_exact, coalesce(sum(maker_pnl_exact), 0) AS maker_pnl_exact,
               sum(pairs) AS pairs
        FROM read_parquet('{CP_DIR}/flow_*.parquet')
        GROUP BY ALL
    """).df()
    long = flows.groupby(["grp", "maker_arch", "taker_arch"], as_index=False)[
        ["usd", "maker_pnl", "usd_exact", "maker_pnl_exact", "pairs"]].sum()
    save(long, "cp_flow_long")
    for grp in ["other", "updown"]:
        mat = long[long.grp == grp].pivot_table(index="maker_arch", columns="taker_arch", values="maker_pnl",
                                                aggfunc="sum", fill_value=0)
        save(mat.reset_index(), f"cp_matrix_{grp}")
    save(net_by_archetype(flows), "cp_archetype_net")








if __name__ == "__main__":
    main()
