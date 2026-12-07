############################################################
#  [*] flows_v2/flows_common — shared helpers of the study
#
#  "Trace the money flowing into and out of trading wallets,
#  and test whether grouping wallets into traders (entities)
#  sharpens the skill and insider signals out of sample."
#  Paths, periods, the Polymarket infrastructure addresses,
#  the as-of entity builder, the production skill t-score
#  and the bootstrap every script needs.
#
#  Pipeline (each stage reads the caches of the previous):
#
#    00_wallets.py   — every wallet that ever traded
#    01_fetch.py     — the transfer legs from the Polygon RPC
#                      (one shard per 100k blocks)
#    02_flows.py     — legs → per-event tables: deposits,
#                      withdrawals, peer transfers, wallet
#                      USDC legs (cache/*.parquet)
#    03_describe.py  — descriptive tables of the money flows
#    04_entities.py  — the link graph, hubs, as-of entities,
#                      self-trading, makers_v2's heuristics
#    05_units.py     — skill units (V1 + V2 to 2026-06-30)
#                      per (wallet, cluster, known bucket)
#    06_design.py    — design analysis on 2026-04-28 → 06-30
#                      and the frozen test selections
#    07_test.py      — THE one pre-registered test (not run
#                      in the design phase)
#
#  Periods (UTC):
#
#    design   2026-04-28 11:50 (the V2 switch) → 07-01, its
#             outcomes on markets resolved by 07-10 16:00
#    test     07-01 → 10-01, markets resolved by 10-10 16:00
#             (the markets_v2 export) — touched once
#
#  Wallet keys: wid = DuckDB hash(address) (UBIGINT), the
#  same key research/insiders_v2's caches use, so its probe
#  frame joins without a dictionary.
############################################################


import os
import sys

# other studies' modules are imported, never written to:
# no __pycache__ lands in their folders
sys.dont_write_bytecode = True

import numpy as np
import pandas as pd

sys.path.insert(0, "/research/common")
sys.path.insert(1, "/research/insiders_v2")
import research_common  # noqa: E402
from research_common import connect, CUTOVER_EPOCH, CUTOVER_BLOCK  # noqa: E402,F401

STUDY = "/research/flows_v2"
CACHE = os.environ.get("FLOWS_CACHE", f"{STUDY}/cache")
RESULTS = os.environ.get("FLOWS_RESULTS", f"{STUDY}/results")
TMP = f"{CACHE}/tmp"

# hard cap on DuckDB's spill (the host disk is shared with
# the production database and the other studies)
MAX_SPILL = os.environ.get("FLOWS_MAX_SPILL", "4GB")

# 01_fetch's outputs and 00_wallets'
LEGS_GLOB = f"{CACHE}/flows/*.parquet"
STATS_GLOB = f"{CACHE}/flows_stats/*.parquet"
WALLETS_PATH = f"{CACHE}/wallets.parquet"

# 02_flows' per-event tables, one file per kind and shard
# (a shard is processed once 01_fetch has written its
# stats file — the legs file alone may still be in
# progress)
EVENTS_DIR = f"{CACHE}/events"
EVENT_KINDS = ("deposits", "withdrawals", "peers", "wallet_usdc", "txs")
EVENTS_GLOB = {kind: f"{EVENTS_DIR}/{kind}_*.parquet" for kind in EVENT_KINDS}

# 04_entities' link edges (one row per address pair, first
# time seen) and 05_units' skill units
EDGES_PATH = f"{CACHE}/edges.parquet"
MARKETS_PATH = f"{CACHE}/markets.parquet"
UNITS_DIR = f"{CACHE}/units"
V2POS_DIR = f"{CACHE}/v2pos"

# research/insiders_v2's caches this study reads (never
# writes): the V2 probe frame, the measured fee schedule
INS = "/research/insiders_v2"
INS_PROBES_V2 = f"{INS}/cache/probes_v2.parquet"
INS_MARKETS = f"{INS}/cache/markets.parquet"

# Periods (UTC epochs)
DESIGN_START = CUTOVER_EPOCH   # 2026-04-28 11:50, the V1 → V2 switch
DESIGN_MID = 1780272000        # 2026-06-01 00:00 — the design skill snapshot
DESIGN_END = 1782864000        # 2026-07-01 00:00 — test starts
DESIGN_RES_EDGE = 1783699200   # 2026-07-10 16:00 — design outcomes resolved by
TEST_END = 1790812800          # 2026-10-01 00:00
RES_EDGE = 1791648000          # 2026-10-10 16:00 — the markets_v2 export

# The V2 era's first block (01_fetch starts its shards at
# 86,100,000; the first ~28k blocks are still V1)
V2_BLOCK = CUTOVER_BLOCK

# Skill snapshots: a market's position counts in snapshot k
# when its resolution was known before SNAPSHOTS[k] (kbin =
# the bucket of its known time, 05_units.py)
SNAPSHOTS = [DESIGN_START, DESIGN_MID, DESIGN_END]

# The production skill score (django/analytics/skill.py,
# research/skill FINDINGS §8): clusters a wallet needs, the
# pooled variance's prior weight in units, its turnover
# strata and the wallets a stratum needs for its own median
MIN_UNITS = 20
K_POOL = 5
STRATA = np.array([1e3, 1e4, 1e5, 1e6])
MIN_POOL = 30

# Entity status of a signal wallet (06_design, 07_test):
# the skill bars τ of status (a), and how much older a
# member's first fill must be to count as history
TAUS = (1.0, 2.0, 3.0)
HISTORY_S = 7 * 86400

# Universes, never pooled (research brief rule 6)
UNI = {"rest": 0, "updown": 1}
UPDOWN = "crypto_updown"

# The tokens of 01_fetch's `token` column
PUSD, USDC_E, USDC = 1, 2, 3
ZERO = "0x" + "0" * 40

# Polymarket's own contracts, never a wallet's counterparty
# or a funding source: the exchanges, the CTF side (from
# 01_fetch) and the pUSD contract
EXCHANGES = {
    "0x4bfb41d5b3570defd03c39a9a4d8de6bd8b8982e",   # V1 CTF exchange
    "0xc5d563a36ae78145c45a50134d48a1215220f80a",   # V1 neg-risk exchange
    "0xe111180000d2663c0091e4f400237545b87b996b",   # V2 CTF exchange
    "0xe2222d279d744050d28e00520010520000310f59",   # V2 neg-risk exchange
}
CTF_SIDE = {
    "0x4d97dcd97ec945f40cf65f87097ace5ea0476045",   # the CTF
    "0xd91e80cf2e7be2e162c6513ced06f1dd0da35296",   # the neg-risk adapter
    "0x3a3bd7bb9528e159577f7c2e685cc81a765002e2",   # its wrapped collateral
}
PUSD_CONTRACT = "0xc011a7e12a19f7b1f670d46f03b03f3342e82dfb"

# The pUSD plumbing, identified by behaviour on the first
# shards (02_flows header; FINDINGS §1): every deposit's
# USDC.e lands in the reserve and every withdrawal's comes
# out of it; the relay-fee collector takes a ~2% fee leg on
# relayed pUSD transfers (and, later in the period, on
# relayed withdrawals)
PUSD_PLUMBING = {
    "0xc417fd8e9661c0d2120b64a04bb3278c17e99db1": "reserve",
    "0x115f48dc2a731aa16251c6d6e1befc42f92accc9": "fee",
}
RESERVE = "0xc417fd8e9661c0d2120b64a04bb3278c17e99db1"
FEE_COLLECTOR = "0x115f48dc2a731aa16251c6d6e1befc42f92accc9"

# Never a link: Polymarket's own contracts and the zero
# address
INFRA = EXCHANGES | CTF_SIDE | {PUSD_CONTRACT, ZERO} | set(PUSD_PLUMBING)

# Link types (04_entities): the bit of each in the edge
# list's s<bit> columns (the first time that type linked
# the pair). The main entity definition uses the first
# three — a plain pUSD transfer, a shared deposit route, a
# shared payer (in-tx behind a routed deposit, or the
# sender of USDC.e / USDC into a wallet: the classic path,
# whose wrap is the wallet's own); cash-out addresses and
# relay-fee transfers (payments to services: 02_flows) are
# sensitivities only
LINK_BITS = {"peer": 1, "route": 2, "payer": 4, "cashout": 8, "relayed": 16}
LINKS_MAIN = ("peer", "route", "payer")

# A money link needs at least this much moved: dust is
# sprayed at wallets by the hundred thousand (the median
# outside → wallet pUSD leg of the first shards is $0.007),
# and a duster that hits K wallets or fewer would link them
LINK_MIN_USD = 1.0

# Hub cuts: the scan of 04_entities, the sensitivity set of
# every design table, and the main one. The rule, fixed
# before any flow was looked at: K_MAIN = 10, the middle of
# the brief's 5 / 10 / 25, unless the design graph (links
# before 07-01, main link set) percolates at 10 — and then
# 5. "Percolates" was first set at a largest entity above
# 1% of the wallets in multi-wallet entities; the first
# structural scan (10 days of flows, no outcome looked at)
# put K = 5 and K = 10 at 1.5% / 1.3% with no giant
# component and K = 25 at 38%, so the bar became
# PERCOLATION = 10% or more than 1,000 wallets. On the full
# design graph K = 10's largest entity holds 1,769 wallets
# (3.3%): over the size bound, so K_MAIN = 5 (largest 302)
K_SCAN = (2, 3, 5, 10, 25, 50, 100, 10 ** 9)
KS = (5, 10, 25)
K_MAIN = 5
PERCOLATION = 0.10








############################################################
# study_connect
############################################################
#
# The study's DuckDB connection inside the brief's budget
# (2 threads, 8 GB — the fetcher shares the host's CPUs),
# spilling to cache/tmp under a hard cap, UTC timestamps,
# numpy / BLAS pools held to the same 2 threads.
#
# Used by:
#   - every numbered script of this study
############################################################

def study_connect(threads=2, memory="8GB"):
    os.makedirs(RESULTS, exist_ok=True)
    os.makedirs(TMP, exist_ok=True)
    from threadpoolctl import threadpool_limits
    threadpool_limits(limits=threads)
    con = connect(threads=threads, memory=memory, temp=TMP)
    con.execute("SET TimeZone = 'UTC'")
    con.execute(f"SET max_temp_directory_size = '{MAX_SPILL}'")
    return con








############################################################
# log
############################################################
#
# Timestamped progress line, flushed at once so the run log
# of a container shows it immediately.
#
# Used by:
#   - every numbered script of this study
############################################################

def log(msg):
    print(f"[{pd.Timestamp.now(tz='UTC'):%H:%M:%S}] {msg}", flush=True)








############################################################
# save
############################################################
#
# One results table as results/<name>.csv (6 decimals),
# echoed so the run log carries every reported number.
# Results never hold a wallet address (the study's no-de-
# anonymization rule): callers drop address columns first.
#
# Used by:
#   - every numbered script of this study
############################################################

def save(df, name, echo=True, show=60):
    os.makedirs(RESULTS, exist_ok=True)
    df.round(6).to_csv(f"{RESULTS}/{name}.csv", index=False)
    if echo:
        with pd.option_context("display.width", 250, "display.max_columns", 60, "display.max_rows", show):
            print(f"\n== {name} ({len(df)} rows)", flush=True)
            print(df.head(show).round(4).to_string(index=False), flush=True)








############################################################
# skill_scores
############################################################
#
# The production skill t-score (django/analytics/skill.py,
# exactly) from per-holder sufficient statistics — a frame
# with uni, n (clusters), P, U, PP, PU, UU, VP — where a
# holder is a wallet or an entity (its members' units
# pooled per cluster):
#
#   roi    = P / U
#   resid  = max(PP − 2·roi·PU + roi²·UU, 0)
#   s2     = median(resid / UU) over holders with n ≥ 5 in
#            the turnover stratum [0,1k) [1k,10k) [10k,100k)
#            [100k,1M) ≥1M of the universe (≥ MIN_POOL of
#            them, else the universe's overall median)
#   var    = max((n·v_own + K·s2·UU/U²)/(n + K), VP/U²),
#            v_own = resid/U² · n/(n−1) (0 for n = 1)
#   score  = roi / √var, NULL under MIN_UNITS clusters
#
# `pool` (from an earlier call's second return value) fixes
# the strata medians instead of fitting them — a set of
# signal-time entities is scored with its snapshot's pool.
# Returns (frame with roi, var, score; the pool table).
#
# Used by:
#   - 06_design.py, 07_test.py
############################################################

def skill_scores(st, pool=None):
    st = st[(st.U > 0) & (st.UU > 0)].copy()
    st["roi"] = st.P / st.U
    st["resid"] = np.maximum(st.PP - 2 * st.roi * st.PU + st.roi ** 2 * st.UU, 0)
    st["stratum"] = np.searchsorted(STRATA, st.U.to_numpy(), side="right")
    st["s2_own"] = st.resid / st.UU
    if pool is None:
        rows = []
        for uni, g in st[st.n >= 5].groupby("uni"):
            overall = g.s2_own.median()
            for s in range(len(STRATA) + 1):
                gs = g[g.stratum == s]
                rows.append({"uni": uni, "stratum": s, "holders": len(gs),
                             "s2": gs.s2_own.median() if len(gs) >= MIN_POOL else overall})
        pool = pd.DataFrame(rows)
    st = st.merge(pool[["uni", "stratum", "s2"]], on=["uni", "stratum"], how="left")
    n = st.n.to_numpy(float)
    with np.errstate(invalid="ignore", divide="ignore"):
        v_own = np.where(n >= 2, st.resid / st.U ** 2 * n / np.maximum(n - 1, 1), 0)
        var = np.maximum((n * v_own + K_POOL * st.s2.fillna(0) * st.UU / st.U ** 2) / (n + K_POOL), st.VP / st.U ** 2)
        st["var"] = var
        st["score"] = np.where((n >= MIN_UNITS) & (var > 0), st.roi / np.sqrt(var), np.nan)
    return st.drop(columns=["resid", "s2_own"]), pool








############################################################
# LinkGraph
############################################################
#
# The as-of entity builder over 04_entities' edge list (one
# row per address pair: a, b — address hashes — and s, the
# first time the pair was linked). Entities are the
# connected components of the ACTIVE edges, with hubs cut
# out:
#
#   deg(x, t)  distinct neighbours of x linked before t
#   hub(x, t)  deg(x, t) > K — the routers, exchanges and
#              payout services that touch everyone; h(x) is
#              the time of x's (K+1)-th neighbour, so x is a
#              hub at t iff h(x) < t
#   active     an edge (a, b, s) is active at t iff s < t
#              and neither end is a hub at t
#
# Degrees only grow, so a hub never comes back, but its
# edges die when it crosses K — components cannot be built
# by one incremental union-find. snapshot(T) is exact (one
# connected_components over the active edges); entity
# lookups at arbitrary times (signals) use the snapshot at
# the start of the UTC day plus that day's edges up to t,
# each usable if neither end is a hub at the edge's own
# time (an end that turns hub later the same day keeps its
# day's unions until the next snapshot — the one
# approximation, toward over-merging, within a day).
#
# Node ids are dense indices over every address of the edge
# list plus the extra ids passed in (wallets with no link);
# `is_wallet` marks the trading wallets — entity members are
# wallets only, routes and payers just carry the links.
#
# Used by:
#   - 04_entities.py, 06_design.py, 07_test.py
############################################################

class LinkGraph:






    ############################################################
    # LinkGraph.__init__
    ############################################################
    #
    # edges: frame with a, b (UBIGINT address hashes) and s
    # (epoch); wallet_ids: the UBIGINT hashes of the trading
    # wallets; K: the hub cut. Builds the dense ids, the sorted
    # edge arrays and every node's hub time.
    #
    # Used by:
    #   - 04_entities.py, 06_design.py, 07_test.py
    ############################################################

    def __init__(self, edges, wallet_ids, K, extra_ids=None):
        ids = [edges.a.to_numpy(np.uint64), edges.b.to_numpy(np.uint64)]
        if extra_ids is not None:
            ids.append(np.asarray(extra_ids, dtype=np.uint64))
        self.ids = np.unique(np.concatenate(ids))
        self.n = len(self.ids)
        self.K = K
        order = np.argsort(edges.s.to_numpy(), kind="stable")
        self.a = np.searchsorted(self.ids, edges.a.to_numpy(np.uint64)[order])
        self.b = np.searchsorted(self.ids, edges.b.to_numpy(np.uint64)[order])
        self.s = edges.s.to_numpy(np.int64)[order]
        self.is_wallet = np.isin(self.ids, np.asarray(wallet_ids, dtype=np.uint64))
        self.h = self.hub_times()






    ############################################################
    # LinkGraph.hub_times
    ############################################################
    #
    # h(x): the first-link time of x's (K+1)-th distinct
    # neighbour (+inf below K+1). The edge list holds one row
    # per pair, so every row is a new neighbour of both ends.
    #
    # Used by:
    #   - LinkGraph.__init__ (above)
    ############################################################

    def hub_times(self):
        nodes = np.concatenate([self.a, self.b])
        times = np.concatenate([self.s, self.s])
        order = np.lexsort((times, nodes))
        nodes, times = nodes[order], times[order]
        starts = np.r_[0, np.flatnonzero(np.diff(nodes)) + 1] if len(nodes) else np.array([], int)
        counts = np.diff(np.r_[starts, len(nodes)])
        h = np.full(self.n, np.iinfo(np.int64).max, dtype=np.int64)
        big = counts > self.K
        h[nodes[starts[big]]] = times[starts[big] + self.K]
        return h






    ############################################################
    # LinkGraph.degree
    ############################################################
    #
    # deg(x, T) for every node: distinct neighbours linked
    # before T.
    #
    # Used by:
    #   - 03_describe.py, 04_entities.py (hub tables)
    ############################################################

    def degree(self, T):
        m = self.s < T
        return np.bincount(self.a[m], minlength=self.n) + np.bincount(self.b[m], minlength=self.n)






    ############################################################
    # LinkGraph.snapshot
    ############################################################
    #
    # The exact entities at T: component labels (dense, one
    # per node — an unlinked node is its own component) of
    # the edges active at T.
    #
    # Used by:
    #   - 04_entities.py, 06_design.py, 07_test.py; at() (below)
    ############################################################

    def snapshot(self, T):
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
        m = (self.s < T) & (self.h[self.a] >= T) & (self.h[self.b] >= T)
        g = coo_matrix((np.ones(int(m.sum()), dtype=np.int8), (self.a[m], self.b[m])), shape=(self.n, self.n))
        return connected_components(g, directed=False)[1]






    ############################################################
    # LinkGraph.wallet_entities
    ############################################################
    #
    # A snapshot as a wallet → entity frame: wid (address
    # hash), ent (the smallest member wid — stable across
    # snapshots for an unchanged entity) and size (trading
    # wallets in it), for the wallets of multi-wallet
    # entities only (everyone else is a singleton).
    #
    # Used by:
    #   - 04_entities.py, 06_design.py, 07_test.py
    ############################################################

    def wallet_entities(self, labels):
        w = np.flatnonzero(self.is_wallet)
        lab = labels[w]
        size = np.bincount(lab, minlength=labels.max() + 1 if len(labels) else 0)
        keep = size[lab] >= 2
        w, lab = w[keep], lab[keep]
        frame = pd.DataFrame({"wid": self.ids[w], "lab": lab})
        frame["ent"] = frame.groupby("lab").wid.transform("min")
        frame["size"] = frame.groupby("lab").wid.transform("size")
        return frame.drop(columns="lab")






    ############################################################
    # LinkGraph.at
    ############################################################
    #
    # Entity lookups at arbitrary times: queries (frame with
    # qid, wid, t) → (sizes: qid, n_members — the OTHER trading
    # wallets of the query wallet's entity at t; members: qid,
    # member_wid, listed only when n_members ≤ max_members).
    # Per UTC day: the snapshot at the day start, then the
    # day's edges (usable when neither end is a hub at the
    # edge's own time) merged into it by union-find in time
    # order, each query answered after the edges strictly
    # before its t (class banner). A query wallet absent from
    # the graph has no links at all (n_members 0).
    #
    # Used by:
    #   - 06_design.py, 07_test.py
    ############################################################

    def at(self, queries, max_members=1000):
        out_q, out_m, sizes = [], [], {}
        q = queries.sort_values("t")
        qw = q.wid.to_numpy(np.uint64)
        qnode = np.searchsorted(self.ids, qw)
        known = (qnode < self.n) & (self.ids[np.minimum(qnode, self.n - 1)] == qw)
        q = q.assign(node=np.where(known, qnode, -1))[known]
        days = (q.t.to_numpy(np.int64) // 86400) * 86400
        w = np.flatnonzero(self.is_wallet)
        for day in np.unique(days):
            dq = q[days == day]
            labels = self.snapshot(day)


            # STEP 1: wallet members and wallet counts per
            # snapshot label
            # ============================================
            order = np.argsort(labels[w], kind="stable")
            w_sorted, lab_sorted = w[order], labels[w][order]
            n_wallets = np.bincount(labels[w], minlength=int(labels.max()) + 1)


            # STEP 2: the day's edges, usable at their own time
            # =================================================
            lo, hi = np.searchsorted(self.s, [day, day + 86400])
            ea, eb, es = self.a[lo:hi], self.b[lo:hi], self.s[lo:hi]
            ok = (self.h[ea] > es) & (self.h[eb] > es)
            ea, eb, es = labels[ea[ok]], labels[eb[ok]], es[ok]
            parent, children = {}, {}

            def find(x):
                root = x
                while parent.get(root, root) != root:
                    root = parent[root]
                while parent.get(x, x) != root:
                    parent[x], x = root, parent[x]
                return root


            # STEP 3: queries in time order, each after the
            # edges strictly before it
            # =============================================
            i = 0
            for qid, node, t in zip(dq.qid.to_numpy(), dq.node.to_numpy(), dq.t.to_numpy(np.int64)):
                while i < len(es) and es[i] < t:
                    ra, rb = find(ea[i]), find(eb[i])
                    if ra != rb:
                        parent[rb] = ra
                        children.setdefault(ra, [ra]).extend(children.pop(rb, [rb]))
                    i += 1
                labs = children.get(find(labels[node]), [labels[node]])
                total = int(sum(n_wallets[lab] for lab in labs)) - int(self.is_wallet[node])
                sizes[qid] = total
                if total == 0 or total > max_members:
                    continue
                for lab in labs:
                    a, b = np.searchsorted(lab_sorted, [lab, lab + 1])
                    members = self.ids[w_sorted[a:b]]
                    members = members[members != self.ids[node]]
                    out_q.append(np.full(len(members), qid))
                    out_m.append(members)
        sizes = pd.DataFrame({"qid": list(sizes.keys()), "n_members": list(sizes.values())})
        sizes = queries[["qid"]].merge(sizes, on="qid", how="left").fillna({"n_members": 0})
        sizes["n_members"] = sizes.n_members.astype(np.int64)
        if not out_q:
            return sizes, pd.DataFrame({"qid": pd.Series(dtype=queries.qid.dtype),
                                        "member_wid": pd.Series(dtype=np.uint64)})
        members = pd.DataFrame({"qid": np.concatenate(out_q), "member_wid": np.concatenate(out_m).astype(np.uint64)})
        return sizes, members








############################################################
# units_sql
############################################################
#
# SQL subquery: the units known at skill snapshot k (05_units
# kbins 0..k summed, widened from the FLOAT on disk to
# DOUBLE first) — wid, uni, cid, p (PnL), u (turnover), vp
# (fair-price variance) — of the units with a known position
# by then.
#
# Used by:
#   - holder_stats (below), 06_design.py, 07_test.py
############################################################

def units_sql(k):
    p, u, vp = (" + ".join(f"{c}{j}::DOUBLE" for j in range(k + 1)) for c in ("p", "u", "vp"))
    return (f"(SELECT wid, uni, cid, {p} AS p, {u} AS u, {vp} AS vp "
            f"FROM read_parquet('{UNITS_DIR}/*.parquet') WHERE {u} > 0)")








############################################################
# holder_stats
############################################################
#
# The skill score's sufficient statistics per holder and
# universe at snapshot k: wallets (ent_map None), or
# entities — the multi-wallet entities of `ent_map` (wid →
# ent) with their members' units pooled PER CLUSTER first
# (a cluster two members traded is one unit, not two), plus
# every other wallet as its own holder (from `wallet_stats`,
# the wallet-level frame of the same snapshot, when given —
# it does not depend on the map). holder = the wallet's wid
# or the entity's ent (its smallest member wid). Returns the
# frame skill_scores takes.
#
# Used by:
#   - 06_design.py, 07_test.py
############################################################

def holder_stats(con, k, ent_map=None, wallet_stats=None):
    moments = "count(*)::BIGINT AS n, sum(p) AS P, sum(u) AS U, sum(p * p) AS PP, sum(p * u) AS PU, " \
              "sum(u * u) AS UU, sum(vp) AS VP"
    if ent_map is None:
        return con.execute(f"SELECT wid AS holder, uni, {moments} FROM {units_sql(k)} GROUP BY 1, 2").df()
    con.register("hs_ent", ent_map[["wid", "ent"]])
    multi = con.execute(f"""
        SELECT ent AS holder, uni, {moments}
        FROM (SELECT e.ent, x.uni, x.cid, sum(x.p) AS p, sum(x.u) AS u, sum(x.vp) AS vp
              FROM {units_sql(k)} x JOIN hs_ent e USING (wid) GROUP BY 1, 2, 3)
        GROUP BY 1, 2
    """).df()
    if wallet_stats is None:
        wallet_stats = holder_stats(con, k)
    con.unregister("hs_ent")
    single = wallet_stats[~wallet_stats.holder.isin(ent_map.wid)]
    return pd.concat([multi.assign(multi=True), single.assign(multi=False)], ignore_index=True)








############################################################
# group_roi_boot
############################################################
#
# Pooled ROI (Σ PnL / Σ turnover) of the next-period fills
# of several wallet groups, with 95% CIs from a Poisson(1)
# bootstrap over clusters (the skill units: events, up/down
# end minutes) that reweights every group with the SAME
# draws — so the difference of the last two groups (paired:
# a wallet may sit in both) gets its own CI. nx: frame with
# wid, cid, pnl, usd; groups: {name: array of wids}.
# Returns (one row per group, the difference row).
#
# Used by:
#   - 06_design.py, 07_test.py
############################################################

def group_roi_boot(nx, groups, n_boot=2000, seed=11, alpha=0.05):
    names = list(groups)
    cid_codes, cid_inv = np.unique(nx.cid.to_numpy(np.uint64), return_inverse=True)
    sums = {}
    for name in names:
        m = np.isin(nx.wid.to_numpy(np.uint64), np.asarray(groups[name], dtype=np.uint64))
        sums[name] = (np.bincount(cid_inv[m], weights=nx.pnl.to_numpy()[m], minlength=len(cid_codes)),
                      np.bincount(cid_inv[m], weights=nx.usd.to_numpy()[m], minlength=len(cid_codes)))
    rng = np.random.default_rng(seed)
    reps = {name: [] for name in names}
    chunk = max(1, min(n_boot, 20_000_000 // max(len(cid_codes), 1)))
    for start in range(0, n_boot, chunk):
        w = rng.poisson(1.0, (min(chunk, n_boot - start), len(cid_codes))).astype(np.float64)
        for name in names:
            pnl, usd = sums[name]
            with np.errstate(invalid="ignore", divide="ignore"):
                reps[name].append((w @ pnl) / (w @ usd))
    q = lambda a: np.nanpercentile(a, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    rows = []
    for name in names:
        pnl, usd = sums[name]
        r = np.concatenate(reps[name])
        lo, hi = q(r)
        rows.append({"group": name, "wallets": int(len(groups[name])), "clusters": int((usd > 0).sum()),
                     "usd": usd.sum(), "pnl": pnl.sum(), "roi": pnl.sum() / usd.sum() if usd.sum() else np.nan,
                     "roi_lo": lo, "roi_hi": hi})
    diff = None
    if len(names) >= 2:
        a, b = names[-1], names[-2]
        d = np.concatenate(reps[a]) - np.concatenate(reps[b])
        lo, hi = q(d)
        diff = {"diff": f"{a} − {b}", "roi_diff": rows[-1]["roi"] - rows[-2]["roi"], "lo": lo, "hi": hi,
                "share_boot_above_0": float(np.nanmean(d > 0))}
    return pd.DataFrame(rows), diff








############################################################
# floored_ci
############################################################
#
# The floored-variance check of the house pass bars
# (favorites_v2 fav_stats.cell_means, uma_v2): the mean
# return of $1 bets with its cluster-robust (CR1) SE, the
# SE floored at the fair-price null SE — what the mean's SE
# would be if every bet won with probability equal to its
# entry price q:
#
#   se_null = sqrt(Σ (1 − q) / q) / n
#
# and the normal CI on max(se_cl, se_null). Returns a dict
# (mean, se_cl, se_null, lo_floor, hi_floor, clusters).
#
# Used by:
#   - bet_stats (below)
############################################################

def floored_ci(ret, q, cluster, z=1.959964):
    ret, q = np.asarray(ret, float), np.asarray(q, float)
    n = len(ret)
    if n < 2:
        return {"mean": float(ret.mean()) if n else np.nan}
    mean = ret.mean()
    frame = pd.DataFrame({"r": ret, "c": np.asarray(cluster)})
    g = frame.groupby("c").r.agg(["sum", "size"])
    G = len(g)
    se_cl = np.sqrt(G / max(G - 1, 1) * ((g["sum"] - g["size"] * mean) ** 2).sum()) / n
    se_null = np.sqrt(((1 - q) / q).sum()) / n
    se = max(se_cl, se_null)
    return {"mean": mean, "se_cl": se_cl, "se_null": se_null, "lo_floor": mean - z * se, "hi_floor": mean + z * se,
            "clusters": G}








############################################################
# build_edges
############################################################
#
# The event tables → cache/edges.parquet (04_entities
# header): every
# address pair a link type joined, with the first time per
# type —
#
#   peer      a plain pUSD transfer (not relayed)
#   route     wallet — the deposit route, unless the route is
#             the wallet itself
#   payer     wallet — the in-tx payer of a routed deposit;
#             wallet — the sender of USDC.e / USDC into it
#   cashout   wallet — a withdrawal's recipient; wallet — the
#             receiver of USDC.e / USDC it sent out
#   relayed   a relay-fee pUSD transfer (a service payment)
#
# Polymarket's own contracts and the zero address never
# link, nor does a movement under LINK_MIN_USD (dust); self
# pairs are dropped.
#
# Used by:
#   - 03_describe.py (before the hub table), 04_entities.py
############################################################

def build_edges(con):
    infra = ", ".join(f"'{a}'" for a in sorted(INFRA))
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE e0 AS
        SELECT src AS x, dst AS y, ts, CASE WHEN relayed THEN {LINK_BITS['relayed']} ELSE {LINK_BITS['peer']} END AS t
        FROM read_parquet('{EVENTS_GLOB['peers']}') WHERE amount >= {LINK_MIN_USD}
        UNION ALL
        SELECT wallet, route, ts, {LINK_BITS['route']} FROM read_parquet('{EVENTS_GLOB['deposits']}')
        WHERE route IS NOT NULL AND route NOT IN ({infra}) AND amount >= {LINK_MIN_USD}
        UNION ALL
        SELECT wallet, payer, ts, {LINK_BITS['payer']} FROM read_parquet('{EVENTS_GLOB['deposits']}')
        WHERE payer IS NOT NULL AND payer IS DISTINCT FROM route AND payer NOT IN ({infra}) AND amount >= {LINK_MIN_USD}
        UNION ALL
        SELECT wallet, cp, ts, CASE WHEN inflow THEN {LINK_BITS['payer']} ELSE {LINK_BITS['cashout']} END
        FROM read_parquet('{EVENTS_GLOB['wallet_usdc']}')
        WHERE cp NOT IN ({infra}) AND amount >= {LINK_MIN_USD}
        UNION ALL
        SELECT wallet, recipient, ts, {LINK_BITS['cashout']} FROM read_parquet('{EVENTS_GLOB['withdrawals']}')
        WHERE recipient IS NOT NULL AND recipient NOT IN ({infra}) AND amount >= {LINK_MIN_USD}
    """)
    firsts = ", ".join(f"min(ts) FILTER (WHERE t = {bit}) AS s{bit}" for bit in LINK_BITS.values())
    con.execute(f"""
        COPY (
            SELECT least(hash(x), hash(y)) AS a, greatest(hash(x), hash(y)) AS b, {firsts}, count(*)::INTEGER AS events
            FROM e0 WHERE x <> y
            GROUP BY 1, 2
        ) TO '{EDGES_PATH}.tmp' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.replace(f"{EDGES_PATH}.tmp", EDGES_PATH)
    con.execute("DROP TABLE e0")








############################################################
# load_wallets
############################################################
#
# Every trading wallet (00_wallets.py) as wid (address
# hash), first_epoch (first fill, V1 or V2) and
# first_epoch_v2 — no addresses.
#
# Used by:
#   - 03_describe.py, 04_entities.py, 06_design.py,
#     07_test.py
############################################################

def load_wallets(con):
    return con.execute(f"""
        SELECT hash(address) AS wid, first_epoch, first_epoch_v2 FROM read_parquet('{WALLETS_PATH}')
    """).df()








############################################################
# load_edges
############################################################
#
# The edge list for one link set: pairs (a, b) that some
# link type of `links` joined, s = the first time any of
# them did; with `until`, only pairs linked before it (the
# as-of cut of the whole graph — LinkGraph then applies the
# hub rule as of each query time).
#
# Used by:
#   - 04_entities.py, 06_design.py, 07_test.py
############################################################

def load_edges(con, links=LINKS_MAIN, until=None):
    cols = ", ".join(f"s{LINK_BITS[link]}" for link in links)
    s = f"least({cols})" if len(links) > 1 else cols
    cut = f"AND {s} < {int(until)}" if until is not None else ""
    return con.execute(f"""
        SELECT a, b, {s} AS s FROM read_parquet('{EDGES_PATH}') WHERE {s} IS NOT NULL {cut}
    """).df()








############################################################
# member_scores
############################################################
#
# The pooled skill of a set of member lists (qid → member
# wids) at snapshot k: each query's members' units pooled per
# cluster, scored in the rest universe with the given
# variance pool. Returns per qid: n (pooled units), score.
#
# Used by:
#   - statuses (below)
############################################################

def member_scores(con, members, k, pool):
    if not len(members):
        return pd.DataFrame(columns=["qid", "m_n", "m_score"])
    con.register("ms_m", members)
    st = con.execute(f"""
        SELECT qid AS holder, uni, count(*)::BIGINT AS n, sum(p) AS P, sum(u) AS U, sum(p * p) AS PP, sum(p * u) AS PU,
               sum(u * u) AS UU, sum(vp) AS VP
        FROM (SELECT m.qid, x.uni, x.cid, sum(x.p) AS p, sum(x.u) AS u, sum(x.vp) AS vp
              FROM ms_m m JOIN {units_sql(k)} x ON x.wid = m.member_wid
              WHERE x.uni = {UNI['rest']}
              GROUP BY 1, 2, 3)
        GROUP BY 1, 2
    """).df()
    con.unregister("ms_m")
    sc, _ = skill_scores(st, pool=pool)
    return sc.rename(columns={"holder": "qid", "n": "m_n", "score": "m_score"})[["qid", "m_n", "m_score"]]








############################################################
# statuses
############################################################
#
# The entity status of every query (qid, wid, t) at its own
# time under hub cut K: members (other wallets of the entity
# at t), history (a member whose first fill is > 7 days
# before t), the members' pooled rest-universe skill at
# snapshot k (m_n units, m_score), and the (a) / (b) / (c)
# label per τ: (a) linked and m_score ≥ τ, (b) linked
# otherwise, (c) unlinked. An entity of more than 1,000
# wallets (LinkGraph.at lists no members — a percolated
# component, which K_MAIN avoids) counts as linked but
# unscored: (b), no history.
#
# Used by:
#   - 06_design.py, 07_test.py
############################################################

def statuses(con, queries, g, wallets, k, pool):
    sizes, members = g.at(queries)
    first = wallets.set_index("wid").first_epoch
    out = queries.merge(sizes, on="qid", how="left")
    if len(members):
        mm = members.merge(queries[["qid", "t"]], on="qid")
        mm["old"] = first.reindex(mm.member_wid.to_numpy()).to_numpy() < mm.t - HISTORY_S
        hist = mm.groupby("qid").old.any().rename("history")
        out = out.merge(hist, on="qid", how="left")
        out = out.merge(member_scores(con, members, k, pool), on="qid", how="left")
    else:
        out = out.assign(history=False, m_n=np.nan, m_score=np.nan)
    out["history"] = out.history.fillna(False).astype(bool)
    out["linked"] = out.n_members > 0
    for tau in TAUS:
        out[f"status_{tau:g}"] = np.where(~out.linked, "c", np.where(out.m_score >= tau, "a", "b"))
    return out








############################################################
# cell_row
############################################################
#
# One scan cell: insiders_v2's follow_stats of the bets plus
# the floored-variance CI of their +30 s net return.
#
# Used by:
#   - 06_design.py, 07_test.py
############################################################

def cell_row(bets, n_boot=1000):
    from insiders_common import follow_stats, DELAYS
    d0 = DELAYS[0]
    row = follow_stats(bets, n_boot=n_boot)
    ok = bets[bets[f"ret_{d0}"].notna()]
    if len(ok) >= 2:
        fl = floored_ci(ok[f"ret_{d0}"], ok[f"q_ask_{d0}"], ok.eid)
        row.update({k: fl[k] for k in ("se_cl", "se_null", "lo_floor", "hi_floor")})
    return row
