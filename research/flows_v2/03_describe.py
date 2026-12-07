############################################################
#  [*] 03_describe — where the money comes from and goes
#
#  Descriptive tables over 02_flows' event tables — every
#  fetched shard (the V2 era, 2026-04-28 onward, as far as
#  the fetch has come; each table says its range). Nothing
#  here feeds a rule.
#
#    flows_daily     per UTC day: deposits, withdrawals, peer
#                    and wallet-USDC legs (count, $, wallets),
#                    the net inflow and its running sum
#    flows_routes    how deposits arrive: route classes by
#                    fan-out (self — the wallet wrapped its
#                    own USDC.e; a route that funded 1, 2–5,
#                    6–25, 26–1,000, >1,000 wallets), with the
#                    in-tx payer's visibility; concentration
#                    of the top routes
#    flows_payers    the visible payers by fan-out class
#    flows_coverage  V2-trading wallets with an observed
#                    deposit / any inflow, by cohort (traded
#                    before the V2 switch, or new in V2)
#    flows_lead      new V2 wallets: first funding → first
#                    trade (lead quantiles, funded-before
#                    shares, the first deposit's size), by
#                    funding kind and by month
#    flows_routes_monthly  the deposit paths month by month
#    flows_peer      the peer-transfer graph: legs and $ by
#                    endpoint type, pairs, degree quantiles,
#                    the largest connected component (no hub
#                    cut)
#    flows_relayed   the relay-fee pUSD transfers by how many
#                    payers their receiver has — payments to
#                    services, never a link
#    flows_hubs      the addresses with the largest fan-out,
#                    by behaviour only (no addresses): roles,
#                    fan-out, $, activity span, own trading
#    flows_supply    net deposits − withdrawals, cumulative,
#                    against the pUSD supply
#
#    python3 /research/flows_v2/03_describe.py
############################################################


import numpy as np
import pandas as pd

from flows_common import study_connect, log, save, build_edges, CACHE, EVENTS_GLOB, EDGES_PATH, WALLETS_PATH, DESIGN_START

# fan-out classes of routes and payers (distinct wallets
# funded)
FAN_EDGES = [0, 1, 5, 25, 1000, np.inf]
FAN_LABELS = ["1", "2-5", "6-25", "26-1000", ">1000"]

# the hub table's depth, and the dust line of the daily
# table
N_HUBS = 40
DUST = 1.0

# the pUSD supply on 2026-10-12 (the coordinator's chain
# probe: totalSupply of the pUSD contract)
PUSD_SUPPLY_1012 = 505.6e6








############################################################
# views
############################################################
#
# Temp views over the event tables (dep, wd, peer, usdc) and
# the trading wallets (w: wid, first fills), plus the time
# range the flows cover.
#
# Used by:
#   - main (below)
############################################################

def views(con):
    for name, kind in (("dep", "deposits"), ("wd", "withdrawals"), ("peer", "peers"), ("usdc", "wallet_usdc")):
        con.execute(f"CREATE OR REPLACE VIEW {name} AS SELECT * FROM read_parquet('{EVENTS_GLOB[kind]}')")
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE w AS
        SELECT hash(address) AS wid, first_epoch, first_epoch_v2 FROM read_parquet('{WALLETS_PATH}')
    """)
    lo, hi = con.execute("""
        SELECT min(ts), max(ts) FROM (SELECT ts FROM dep UNION ALL SELECT ts FROM wd UNION ALL SELECT ts FROM peer)
    """).fetchone()
    return int(lo), int(hi)








############################################################
# daily
############################################################
#
# flows_daily (header), with the dust (< $1) and relayed
# shares split out: tens of thousands of cent-sized
# withdrawals and pUSD legs a day are sweeps and spam. The
# first and last days are partial (the fetch starts at
# block 86,100,000, 2026-04-27 20:00, and ends where it has
# come).
#
# Used by:
#   - main (below)
############################################################

def daily(con):
    df = con.execute(f"""
        WITH d AS (SELECT ts // 86400 * 86400 AS day, count(*) AS deposits, sum(amount) AS dep_usd,
                          count(DISTINCT wallet) AS dep_wallets, count(*) FILTER (WHERE route = wallet) AS dep_self,
                          count(*) FILTER (WHERE amount < {DUST}) AS dep_dust
                   FROM dep GROUP BY 1),
             x AS (SELECT ts // 86400 * 86400 AS day, count(*) AS withdrawals, sum(amount) AS wd_usd,
                          count(DISTINCT wallet) AS wd_wallets, count(*) FILTER (WHERE amount < {DUST}) AS wd_dust,
                          count(*) FILTER (WHERE hops > 1) AS wd_relayed, sum(fee) AS wd_fee
                   FROM wd GROUP BY 1),
             p AS (SELECT ts // 86400 * 86400 AS day, count(*) AS peer_legs, sum(amount) AS peer_usd,
                          count(*) FILTER (WHERE relayed) AS peer_relayed_legs, sum(amount) FILTER (WHERE relayed) AS peer_relayed_usd,
                          count(*) FILTER (WHERE amount < {DUST}) AS peer_dust_legs,
                          count(*) FILTER (WHERE src_wallet AND dst_wallet AND NOT relayed) AS peer_w2w_legs,
                          sum(amount) FILTER (WHERE src_wallet AND dst_wallet AND NOT relayed) AS peer_w2w_usd
                   FROM peer GROUP BY 1),
             u AS (SELECT ts // 86400 * 86400 AS day, count(*) AS usdc_legs, count(*) FILTER (WHERE amount < {DUST}) AS usdc_dust,
                          sum(amount) FILTER (WHERE inflow) AS usdc_in, sum(amount) FILTER (WHERE NOT inflow) AS usdc_out
                   FROM usdc GROUP BY 1)
        SELECT strftime(to_timestamp(day), '%Y-%m-%d') AS date, * EXCLUDE (day)
        FROM d FULL JOIN x USING (day) FULL JOIN p USING (day) FULL JOIN u USING (day)
        ORDER BY day
    """).df().fillna(0)
    df["net_usd"] = df.dep_usd - df.wd_usd
    df["cum_net_usd"] = df.net_usd.cumsum()
    return df








############################################################
# routes
############################################################
#
# flows_routes (header): per route class the routes,
# deposits, $, wallets and the in-tx payer's visibility;
# then the top-1 / 10 / 100 routes' shares (rows 'top_<n>')
# and the largest minter's. A route is the address whose
# USDC.e / USDC went into the pUSD contract for the deposit;
# 'self' = the wallet itself; 'minter (no wrap)' = pUSD
# minted with no USDC wrap in the transaction to a contract
# that passed it on to the wallet (from June, a vanity-
# address bridge / on-ramp minter: the money arrives from
# off this chain); 'none' = minted straight to the wallet
# with no wrap leg.
#
# Used by:
#   - main (below)
############################################################

def routes(con):
    r = con.execute("""
        SELECT route, count(*) AS deposits, sum(amount) AS usd, count(DISTINCT wallet) AS wallets,
               count(*) FILTER (WHERE payer IS NOT NULL) AS payer_visible,
               bool_or(hash(route) IN (SELECT wid FROM w)) AS route_is_wallet
        FROM dep WHERE route IS NOT NULL AND route <> wallet GROUP BY 1
    """).df()
    r["cls"] = pd.cut(r.wallets, FAN_EDGES, labels=FAN_LABELS).astype(str)
    g = r.groupby("cls").agg(routes=("route", "size"), deposits=("deposits", "sum"), usd=("usd", "sum"),
                             wallets=("wallets", "sum"), payer_visible=("payer_visible", "sum"),
                             route_is_wallet=("route_is_wallet", "sum")).reset_index()
    special = con.execute("""
        SELECT CASE WHEN route = wallet THEN 'self' WHEN minted_to IS NOT NULL THEN 'minter (no wrap)' ELSE 'none' END
                   AS cls,
               count(DISTINCT minted_to) AS routes, count(*) AS deposits, sum(amount) AS usd,
               count(DISTINCT wallet) AS wallets, count(*) FILTER (WHERE payer IS NOT NULL) AS payer_visible,
               0 AS route_is_wallet
        FROM dep WHERE route IS NULL OR route = wallet GROUP BY 1
    """).df()
    minters = con.execute("""
        SELECT minted_to, count(*) AS deposits, sum(amount) AS usd FROM dep
        WHERE route IS NULL AND minted_to IS NOT NULL GROUP BY 1 ORDER BY deposits DESC LIMIT 1
    """).df()
    g = pd.concat([special, g], ignore_index=True)
    g["deposit_share"] = g.deposits / g.deposits.sum()
    g["usd_share"] = g.usd / g.usd.sum()
    g["payer_visible_share"] = g.payer_visible / g.deposits
    total_dep, total_usd = g.deposits.sum(), g.usd.sum()
    top = r.sort_values("deposits", ascending=False)
    rows = [{"cls": f"top_{n}", "routes": n, "deposits": top.deposits.head(n).sum(), "usd": top.usd.head(n).sum(),
             "deposit_share": top.deposits.head(n).sum() / total_dep, "usd_share": top.usd.head(n).sum() / total_usd,
             "wallets": top.wallets.head(n).sum()} for n in (1, 10, 100)]
    if len(minters):
        rows.append({"cls": "top_minter", "routes": 1, "deposits": minters.deposits.iloc[0], "usd": minters.usd.iloc[0],
                     "deposit_share": minters.deposits.iloc[0] / total_dep, "usd_share": minters.usd.iloc[0] / total_usd})
    return pd.concat([g, pd.DataFrame(rows)], ignore_index=True)








############################################################
# routes_monthly
############################################################
#
# flows_routes_monthly: per calendar month, deposits and $
# by path — 'self' (the wallet wrapped its own USDC.e: the
# classic path), 'own route' (a route that funded this one
# wallet only, over the whole range: a per-user deposit
# address), 'shared route' (2+ wallets), 'minter (no wrap)'
# (routes banner), 'none' — and the in-tx payer's
# visibility.
#
# Used by:
#   - main (below)
############################################################

def routes_monthly(con):
    return con.execute("""
        WITH fan AS (SELECT route, count(DISTINCT wallet) AS wallets FROM dep
                     WHERE route IS NOT NULL AND route <> wallet GROUP BY 1)
        SELECT strftime(to_timestamp(d.ts), '%Y-%m') AS month,
               CASE WHEN d.route IS NULL AND d.minted_to IS NOT NULL THEN 'minter (no wrap)'
                    WHEN d.route IS NULL THEN 'none' WHEN d.route = d.wallet THEN 'self'
                    WHEN f.wallets = 1 THEN 'own route' ELSE 'shared route' END AS path,
               count(*) AS deposits, sum(d.amount) AS usd, avg((d.payer IS NOT NULL)::INT) AS payer_visible,
               median(d.amount) AS amount_p50
        FROM dep d LEFT JOIN fan f USING (route)
        GROUP BY 1, 2 ORDER BY 1, 2
    """).df()








############################################################
# payers
############################################################
#
# flows_payers (header): the visible in-tx payers by fan-out
# class (distinct wallets they funded), with how many are
# trading wallets themselves.
#
# Used by:
#   - main (below)
############################################################

def payers(con):
    p = con.execute("""
        SELECT payer, count(*) AS deposits, sum(amount) AS usd, count(DISTINCT wallet) AS wallets,
               count(DISTINCT route) AS routes, max(hops) AS max_hops,
               bool_or(hash(payer) IN (SELECT wid FROM w)) AS is_wallet
        FROM dep WHERE payer IS NOT NULL GROUP BY 1
    """).df()
    p["cls"] = pd.cut(p.wallets, FAN_EDGES, labels=FAN_LABELS).astype(str)
    g = p.groupby("cls").agg(payers=("payer", "size"), deposits=("deposits", "sum"), usd=("usd", "sum"),
                             wallets=("wallets", "sum"), payer_is_wallet=("is_wallet", "sum"),
                             routes_p50=("routes", "median")).reset_index()
    g["deposit_share"] = g.deposits / g.deposits.sum()
    return g








############################################################
# coverage
############################################################
#
# flows_coverage (header): V2-trading wallets whose first V2
# fill falls inside the fetched range, by cohort — the share
# with an observed deposit, with any observed inflow
# (deposit, peer pUSD in, USDC in), with an outflow
# (withdrawal, peer out).
#
# Used by:
#   - main (below)
############################################################

def coverage(con, lo, hi):
    return con.execute(f"""
        WITH dep_w AS (SELECT DISTINCT hash(wallet) AS wid FROM dep),
             in_w AS (SELECT hash(wallet) AS wid FROM dep UNION SELECT hash(dst) FROM peer
                      UNION SELECT hash(wallet) FROM usdc WHERE inflow),
             out_w AS (SELECT hash(wallet) AS wid FROM wd UNION SELECT hash(src) FROM peer),
             v AS (SELECT w.wid, CASE WHEN w.first_epoch < {DESIGN_START} THEN 'traded before the switch'
                                      ELSE 'new in V2' END AS cohort
                   FROM w WHERE w.first_epoch_v2 >= {lo} AND w.first_epoch_v2 < {hi})
        SELECT cohort, count(*) AS wallets, avg((d.wid IS NOT NULL)::INT) AS with_deposit,
               avg((i.wid IS NOT NULL)::INT) AS with_inflow, avg((o.wid IS NOT NULL)::INT) AS with_outflow
        FROM v LEFT JOIN dep_w d USING (wid) LEFT JOIN in_w i USING (wid) LEFT JOIN out_w o USING (wid)
        GROUP BY ROLLUP (cohort) ORDER BY cohort
    """).df()








############################################################
# lead
############################################################
#
# flows_lead (header): wallets whose FIRST fill anywhere is
# at least an hour after the fetch starts (so their funding
# is inside the range) and before its end: the first
# observed inflow, whether it came before the first trade,
# the lead time quantiles of those that did, overall, by
# the first funding's kind ('deposit' through a route,
# 'deposit_self', 'peer', 'usdc') and by the month of the
# first fill (rows 'month YYYY-MM').
#
# Used by:
#   - main (below)
############################################################

def lead(con, lo, hi):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE fund AS
        WITH inflow AS (
            SELECT hash(wallet) AS wid, ts, CASE WHEN route = wallet THEN 'deposit_self' ELSE 'deposit' END AS kind,
                   amount FROM dep
            UNION ALL SELECT hash(dst), ts, 'peer', amount FROM peer
            UNION ALL SELECT hash(wallet), ts, 'usdc', amount FROM usdc WHERE inflow
        ), new AS (
            SELECT wid, first_epoch FROM w WHERE first_epoch >= {lo} + 3600 AND first_epoch < {hi}
        )
        SELECT n.wid, n.first_epoch, min(i.ts) AS t_fund, arg_min(i.kind, i.ts) AS kind, arg_min(i.amount, i.ts) AS amount,
               min(i.ts) FILTER (WHERE i.kind LIKE 'deposit%') AS t_dep,
               arg_min(i.amount, i.ts) FILTER (WHERE i.kind LIKE 'deposit%') AS dep_amount
        FROM new n LEFT JOIN inflow i ON i.wid = n.wid AND i.ts <= n.first_epoch
        GROUP BY 1, 2
    """)
    f = con.execute("SELECT * FROM fund").df()
    f["lead_min"] = (f.first_epoch - f.t_fund) / 60
    f["month"] = pd.to_datetime(f.first_epoch, unit="s").dt.strftime("%Y-%m")
    rows = []
    groups = [("all", f)] + list(f[f.t_fund.notna()].groupby("kind")) + [(f"month {m}", g) for m, g in f.groupby("month")]
    for kind, g in groups:
        funded = g[g.t_fund.notna()]
        row = {"kind": kind, "wallets": len(g),
               "funded_before": len(funded) / len(g) if not kind.startswith("deposit") and kind not in ("peer", "usdc") else np.nan,
               "within_1h": (funded.lead_min <= 60).mean(), "within_6h": (funded.lead_min <= 360).mean(),
               "within_24h": (funded.lead_min <= 1440).mean()}
        for q in (0.1, 0.25, 0.5, 0.75, 0.9):
            row[f"lead_min_p{int(q * 100)}"] = funded.lead_min.quantile(q)
        for q in (0.25, 0.5, 0.9):
            row[f"first_amount_p{int(q * 100)}"] = funded.amount.quantile(q)
        row["first_deposit_p50"] = g.dep_amount.median()
        row["first_deposit_p90"] = g.dep_amount.quantile(0.9)
        rows.append(row)
    return pd.DataFrame(rows)








############################################################
# peer_graph
############################################################
#
# flows_peer (header): peer legs and $ by endpoint type
# (trading wallet or not), distinct ordered pairs, out- and
# in-degree quantiles of the senders and receivers.
#
# Used by:
#   - main (below)
############################################################

def peer_graph(con):
    by_type = con.execute("""
        SELECT CASE WHEN src_wallet AND dst_wallet THEN 'wallet → wallet' WHEN src_wallet THEN 'wallet → outside'
                    WHEN dst_wallet THEN 'outside → wallet' ELSE 'outside → outside' END AS endpoints,
               count(*) AS legs, sum(amount) AS usd, count(DISTINCT (src, dst)) AS pairs,
               count(*) FILTER (WHERE relayed) AS relayed_legs, median(amount) AS amount_p50
        FROM peer GROUP BY 1 ORDER BY legs DESC
    """).df()
    deg = con.execute("""
        WITH o AS (SELECT src, count(DISTINCT dst) AS d FROM peer GROUP BY 1),
             i AS (SELECT dst, count(DISTINCT src) AS d FROM peer GROUP BY 1)
        SELECT 'out-degree' AS endpoints, count(*) AS legs, quantile_cont(d, 0.5) AS p50, quantile_cont(d, 0.9) AS p90,
               quantile_cont(d, 0.99) AS p99, max(d) AS max FROM o
        UNION ALL
        SELECT 'in-degree', count(*), quantile_cont(d, 0.5), quantile_cont(d, 0.9), quantile_cont(d, 0.99), max(d) FROM i
    """).df()
    return pd.concat([by_type, deg], ignore_index=True)








############################################################
# relayed
############################################################
#
# flows_relayed: the pUSD transfers whose transaction pays
# the relay-fee collector, by the receiver's number of
# distinct payers (1, 2–3, 4–10, 11–100, > 100): receivers,
# payments, $, the fee, the median payment and fee rate,
# how often a pair ever pays back, how often the receiver
# is newer than the payer, and whether receivers trade
# themselves (design-period V2 turnover) — the evidence that
# these are payments to services, not moves between one
# owner's wallets (so 04 never links on them).
#
# Used by:
#   - main (below)
############################################################

def relayed(con):
    return con.execute(f"""
        WITH r AS (SELECT * FROM peer WHERE relayed AND src_wallet AND dst_wallet),
             d AS (SELECT dst, count(DISTINCT src) AS payers FROM r GROUP BY 1),
             back AS (SELECT DISTINCT a.src, a.dst FROM r a JOIN peer b ON b.src = a.dst AND b.dst = a.src),
             v AS (SELECT wid, usd AS v2_usd FROM read_parquet('{CACHE}/wallet_design.parquet')),
             x AS (
                SELECT r.*, d.payers, (bk.src IS NOT NULL) AS pays_back, ws.first_epoch AS src_first,
                       wd.first_epoch AS dst_first
                FROM r JOIN d USING (dst) LEFT JOIN back bk ON bk.src = r.src AND bk.dst = r.dst
                LEFT JOIN w ws ON ws.wid = hash(r.src) LEFT JOIN w wd ON wd.wid = hash(r.dst)
             ),
             cls AS (
                SELECT dst, CASE WHEN payers = 1 THEN '1' WHEN payers <= 3 THEN '2-3' WHEN payers <= 10 THEN '4-10'
                                 WHEN payers <= 100 THEN '11-100' ELSE '>100' END AS payers_class, payers
                FROM d
             ),
             own AS (SELECT c.payers_class, sum(coalesce(v.v2_usd, 0)) AS receivers_v2_usd
                     FROM cls c LEFT JOIN v ON v.wid = hash(c.dst) GROUP BY 1)
        SELECT c.payers_class, count(DISTINCT x.dst) AS receivers, count(*) AS payments, sum(x.amount) AS usd,
               sum(x.relay_fee) AS fee_usd, median(x.amount) AS amount_p50, median(x.relay_fee / x.amount) AS fee_rate_p50,
               avg(x.pays_back::INT) AS pays_back, avg((x.dst_first > x.src_first)::INT) AS receiver_newer,
               any_value(own.receivers_v2_usd) AS receivers_v2_usd
        FROM x JOIN cls c USING (dst) JOIN own USING (payers_class)
        GROUP BY 1 ORDER BY min(c.payers)
    """).df()








############################################################
# hubs
############################################################
#
# flows_hubs (header): the N_HUBS addresses with the most
# distinct linked addresses (the main link set over every
# fetched flow, as the edge list counts them — dust and
# relay-fee transfers excluded),
# described by what they do — never by address: deposits
# routed and wallets funded through them, deposits paid,
# peer pUSD out / in (legs, counterparties, $), USDC.e /
# USDC sent to wallets or received from them, the span of
# their pUSD activity, whether
# they trade themselves and how much (design-period V2
# turnover).
#
# Used by:
#   - main (below)
############################################################

def hubs(con):
    top = con.execute(f"""
        WITH e AS (SELECT a, b FROM read_parquet('{EDGES_PATH}') WHERE least(s1, s2, s4) IS NOT NULL)
        SELECT x AS h, count(*) AS degree FROM (SELECT a AS x FROM e UNION ALL SELECT b FROM e)
        GROUP BY 1 ORDER BY 2 DESC LIMIT {N_HUBS}
    """).df()
    con.register("hub_top", top)
    df = con.execute(f"""
        WITH r AS (SELECT hash(route) AS h, count(*) AS routed, count(DISTINCT wallet) AS routed_wallets,
                          sum(amount) AS routed_usd, min(ts) AS r0, max(ts) AS r1
                   FROM dep WHERE route IS NOT NULL AND route <> wallet GROUP BY 1),
             p AS (SELECT hash(payer) AS h, count(*) AS paid, count(DISTINCT wallet) AS paid_wallets, sum(amount) AS paid_usd,
                          min(ts) AS p0, max(ts) AS p1
                   FROM dep WHERE payer IS NOT NULL GROUP BY 1),
             po AS (SELECT hash(src) AS h, count(*) AS peer_out, count(DISTINCT dst) AS peer_out_cps, sum(amount) AS peer_out_usd,
                           median(amount) AS peer_out_p50, min(ts) AS o0, max(ts) AS o1
                    FROM peer GROUP BY 1),
             pi AS (SELECT hash(dst) AS h, count(*) AS peer_in, count(DISTINCT src) AS peer_in_cps, sum(amount) AS peer_in_usd,
                           min(ts) AS i0, max(ts) AS i1
                    FROM peer GROUP BY 1),
             ui AS (SELECT hash(cp) AS h, count(*) AS usdc_sent, count(DISTINCT wallet) AS usdc_sent_wallets,
                           sum(amount) AS usdc_sent_usd
                    FROM usdc WHERE inflow GROUP BY 1),
             uo AS (SELECT hash(cp) AS h, count(*) AS usdc_got, count(DISTINCT wallet) AS usdc_got_wallets,
                           sum(amount) AS usdc_got_usd
                    FROM usdc WHERE NOT inflow GROUP BY 1),
             v AS (SELECT wid AS h, usd AS own_v2_usd FROM read_parquet('{CACHE}/wallet_design.parquet'))
        SELECT t.degree, coalesce(r.routed, 0) AS routed, coalesce(r.routed_wallets, 0) AS routed_wallets,
               coalesce(r.routed_usd, 0) AS routed_usd, coalesce(p.paid, 0) AS paid, coalesce(p.paid_wallets, 0) AS paid_wallets,
               coalesce(p.paid_usd, 0) AS paid_usd, coalesce(po.peer_out, 0) AS peer_out,
               coalesce(po.peer_out_cps, 0) AS peer_out_cps, coalesce(po.peer_out_usd, 0) AS peer_out_usd,
               po.peer_out_p50, coalesce(pi.peer_in, 0) AS peer_in, coalesce(pi.peer_in_cps, 0) AS peer_in_cps,
               coalesce(pi.peer_in_usd, 0) AS peer_in_usd, coalesce(ui.usdc_sent_wallets, 0) AS usdc_sent_wallets,
               coalesce(ui.usdc_sent_usd, 0) AS usdc_sent_usd, coalesce(uo.usdc_got_wallets, 0) AS usdc_got_wallets,
               coalesce(uo.usdc_got_usd, 0) AS usdc_got_usd,
               (greatest(r.r1, p.p1, po.o1, pi.i1) - least(r.r0, p.p0, po.o0, pi.i0)) / 86400.0 AS active_days,
               t.h IN (SELECT wid FROM w) AS trades, coalesce(v.own_v2_usd, 0) AS own_v2_usd
        FROM hub_top t LEFT JOIN r USING (h) LEFT JOIN p USING (h) LEFT JOIN po USING (h) LEFT JOIN pi USING (h)
        LEFT JOIN ui USING (h) LEFT JOIN uo USING (h) LEFT JOIN v USING (h)
        ORDER BY t.degree DESC
    """).df()
    con.unregister("hub_top")
    df.insert(0, "hub", np.arange(1, len(df) + 1))
    df.insert(1, "behaviour", [hub_label(r) for r in df.itertuples()])
    return df








############################################################
# hub_label
############################################################
#
# A one-word reading of a hub's dominant role, from its row
# of the hub table: router (deposits of ≥ 100 wallets routed
# through it), payer (paid ≥ 100 wallets' deposits in-tx),
# usdc funder / cash-out sink (sent USDC to / received it
# from ≥ 100 wallets), distributor / collector (pUSD to / from
# ≥ 100 counterparties, little the other way), pass-through
# (both ways), dust (its pUSD out is cents), else mixed.
#
# Used by:
#   - hubs (above)
############################################################

def hub_label(r):
    if r.routed_wallets >= 100:
        return "router"
    if r.paid_wallets >= 100:
        return "payer"
    if r.peer_out_cps >= 100 and (r.peer_out_p50 or 0) < 0.5:
        return "dust"
    if r.peer_out_cps >= 100 and r.peer_in_cps >= 100:
        return "pass-through"
    if r.peer_out_cps >= 100:
        return "distributor"
    if r.peer_in_cps >= 100:
        return "collector"
    if r.usdc_sent_wallets >= 100:
        return "usdc funder"
    if r.usdc_got_wallets >= 100:
        return "cash-out sink"
    return "mixed"








############################################################
# supply
############################################################
#
# flows_supply (header): the running net of deposits minus
# withdrawals at the end of each week, and its last value
# against the pUSD supply of 2026-10-12. Redemption payouts
# also mint pUSD (and splits / merges may wrap or burn it)
# inside CTF transactions, which 01_fetch drops — the net is
# only the flow through the deposit and withdrawal paths,
# not the supply.
#
# Used by:
#   - main (below)
############################################################

def supply(day):
    d = day.assign(week=pd.to_datetime(day.date).dt.to_period("W").astype(str))
    w = d.groupby("week").agg(dep_usd=("dep_usd", "sum"), wd_usd=("wd_usd", "sum"), last_cum=("cum_net_usd", "last"))
    w = w.reset_index()
    w["pusd_supply_1012"] = PUSD_SUPPLY_1012
    return w








############################################################
# main
############################################################
#
# Every table of the header over the event tables as they
# stand.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()
    lo, hi = views(con)
    log(f"flows {pd.Timestamp(lo, unit='s')} → {pd.Timestamp(hi, unit='s')}")
    day = daily(con)
    save(day, "flows_daily", show=10)
    save(supply(day), "flows_supply", show=30)
    save(routes(con), "flows_routes")
    save(routes_monthly(con), "flows_routes_monthly")
    save(payers(con), "flows_payers")
    save(coverage(con, lo, hi), "flows_coverage")
    save(lead(con, lo, hi), "flows_lead")
    save(peer_graph(con), "flows_peer")
    save(relayed(con), "flows_relayed")
    log("edges (for the hub table)")
    build_edges(con)
    save(hubs(con), "flows_hubs", show=N_HUBS)








if __name__ == "__main__":
    main()
