############################################################
#  [*] structure_v2/14_test_robustness — post-hoc checks of
#      the one test (NOT part of the pre-registration)
#
#  Written AFTER 13_test.py's run, on the same test-window
#  trades; nothing here changes a pass / fail. Per
#  registered rule, variants of execution, cost and
#  clustering:
#
#    registered  the rule exactly as 13_test.py evaluated it
#    fee2x       the same trades, the measured fee doubled on
#                every executed leg
#    worst       Q1 / Q2: every leg at the worst price of its
#                fills (the engines' pw prices)
#    fast, slow  Q1 / Q2: the engines' other two latencies,
#                (observe 5 s, act 10 s) and (30 s, 60 s)
#    event_cl    Q2: CI clustered by the strict leg's event
#                (a game's O/U and spread families together;
#                chain-only markets without an event share
#                one category × resolution-day cluster)
#    pit_only    Q3: decisions on a two-sided point-in-time
#                mid only
#    month       per calendar month of the decision
#    ex_top5     without the 5 events that made the most $
#    audit_ok,   Q2: the pairs that pass / fail a re-parse of
#    audit_bad   their two questions (found by reading the
#                test's most profitable families): a date
#                leg's missing year re-inferred from the first
#                occurrence on or after max(first fill - 1 d,
#                resolution - 60 d) — 04_families anchors on
#                resolution - 7 d, so a Yes resolved > 7 days
#                late ("by July 31?" resolved Aug 12) jumped a
#                year and flipped its pair; and a path /
#                strike pair where one number carries a
#                magnitude (K / M / B / T) and the other does
#                not while they differ > 10× (a unit typo:
#                "$225B" vs "$250")
#    design_*    Q2: the same audit on the design runs (V1
#                all, V2 design), per day of their windows
#
#  Output: results/test_robustness.csv (rule, variant,
#  value, trades, events, net return per $ with its CI, the
#  $-weighted mean, profit and stake per day, and the top-5
#  events' share of the $ profit).
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp -e OMP_NUM_THREADS=1 -e STRUCT_TOUCH_TEST=1 \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/structure_v2/14_test_robustness.py
############################################################


import importlib
import os
import sys

import numpy as np
import pandas as pd

from structure_lib import MARKETS_PATH, cluster_means, log, open_con, save

t13 = importlib.import_module("13_test")
fam = importlib.import_module("04_families")
lad = importlib.import_module("09_ladders_report")

# a late resolution (verification, a dispute) can trail a
# "by <date>" deadline by weeks
YEAR_LAG_S = 60 * 86400
UNIT_RATIO = 10








############################################################
# stats
############################################################
#
# The test statistics of one set of trades x (columns ret,
# stake, profit, cluster): trades, events, mean net return
# per $ with its clustered CI, the $-weighted mean, profit
# and stake per day (of the test, or `days`), and the share
# of the $ profit made by the 5 most profitable events.
#
# Used by:
#   - rows, engine_rows, early_rows, design_rows (below)
############################################################

def stats(x, days=None):
    days = days or t13.TEST_DAYS
    x = x[np.isfinite(x.ret)]
    if len(x) < 2:
        return {"trades": len(x), "events": int(x.cluster.nunique()) if len(x) else 0}
    m = cluster_means(x, [], "ret").iloc[0]
    sx = x[np.isfinite(x.stake) & (x.stake > 0)]
    w = cluster_means(sx, [], "ret", w="stake").iloc[0] if len(sx) else {"mean": np.nan}
    pe = x.groupby("cluster").profit.sum().sort_values(ascending=False)
    return {"trades": len(x), "events": int(m.n_clusters), "ret": m["mean"], "ret_lo": m.lo, "ret_hi": m.hi,
            "ret_usd": w["mean"], "profit_per_day": x.profit.sum() / days, "stake_per_day": x.stake.sum() / days,
            "top5_profit_share": pe.head(5).sum() / pe.sum() if pe.sum() > 0 else np.nan}








############################################################
# audit_flags
############################################################
#
# The pairs of ladder trades x (columns ftype, mkt_s, mkt_l)
# whose nesting does not survive a re-parse of the two
# questions (see header): a date pair whose re-inferred
# deadlines no longer make mkt_s the earlier one, or a path
# / strike pair with a magnitude unit on one number only
# and numbers more than UNIT_RATIO times apart. Returns a
# boolean Series aligned with x.
#
# Used by:
#   - engine_rows, design_rows (below)
############################################################

def audit_flags(con, x):
    con.register("aud_legs", pd.DataFrame({"mkt": pd.unique(pd.concat([x.mkt_s, x.mkt_l]))}))
    mk = con.execute(f"""
        SELECT m.mkt, m.question, m.resolved_epoch, coalesce(m.t0_prod, m.created_epoch)::BIGINT AS t0
        FROM read_parquet('{MARKETS_PATH}') m JOIN aud_legs USING (mkt)
    """).df()
    res, t0 = mk.resolved_epoch.astype("float64").to_numpy(), mk.t0.astype("float64").to_numpy()
    a = np.where(np.isfinite(res), np.maximum(t0 - 86400, np.nan_to_num(res) - YEAR_LAG_S), t0 - 86400)
    qn = [" ".join(str(q).lower().split()) for q in mk.question]
    p = [fam.parse_one(q, int(ai)) for q, ai in zip(qn, a)]
    mk = mk.assign(x2=[r[2] if r else np.nan for r in p], rank2=[r[3] if r else np.nan for r in p],
                   mag=[magnitude_of(q) for q in qn]).set_index("mkt")
    xs, xl = x.mkt_s.map(mk.x2), x.mkt_l.map(mk.x2)
    date_bad = (x.ftype == "date") & ~(x.mkt_s.map(mk.rank2) > x.mkt_l.map(mk.rank2))
    num = x.ftype.isin(["path_up", "path_dn", "strike_up", "strike_dn"])
    unit_bad = (num & (x.mkt_s.map(mk.mag) != x.mkt_l.map(mk.mag))
                & ~(np.maximum(xs, xl) <= UNIT_RATIO * np.minimum(xs, xl)))
    return date_bad | unit_bad








############################################################
# magnitude_of
############################################################
#
# Whether the number a path / strike question is parsed by
# (04_families' first matching pattern, as parse_one) has a
# magnitude unit (k, m, b, bn, t); None when none matches.
#
# Used by:
#   - audit_flags (above)
############################################################

def magnitude_of(q):
    for rx in (fam.PATH_UP_RE, fam.PATH_DN_RE, fam.STRIKE_UP_RE, fam.STRIKE_DN_RE):
        m = rx.search(q)
        if m:
            return m.group("unit") not in (None, "%")
    return None








############################################################
# rows
############################################################
#
# The shared variants of one rule's trades x (decision time
# column `tcol`): registered, fee2x (the executed cost plus
# the fee once more: x.cost and x.fee_exec), month, ex_top5.
#
# Used by:
#   - engine_rows, early_rows (below)
############################################################

def rows(rule, x, tcol):
    out = [{"variant": "registered", **stats(x)}]
    cost2 = x.cost + x.fee_exec
    r2 = (x.ret + 1) * x.cost / cost2 - 1
    out.append({"variant": "fee2x", **stats(x.assign(ret=r2, stake=x.stake * cost2 / x.cost, profit=x.stake * cost2 / x.cost * r2))})
    month = pd.to_datetime(x[tcol], unit="s").dt.strftime("%Y-%m")
    for mo, g in x.groupby(month):
        out.append({"variant": "month", "value": mo, **stats(g)})
    pe = x[np.isfinite(x.ret)].groupby("cluster").profit.sum().sort_values(ascending=False)
    out.append({"variant": "ex_top5", **stats(x[~x.cluster.isin(pe.head(5).index)])})
    return [{"rule": rule["id"], **r} for r in out]








############################################################
# engine_rows
############################################################
#
# The variants of a Q1 / Q2 rule: the shared ones, worst
# prices, the fast and slow latencies, and (Q2) the
# event-clustered CI and the parse audit (the audited
# trades also under fee2x and event clustering).
#
# Used by:
#   - main (below)
############################################################

def engine_rows(con, rule, ckey):
    ev = t13.eval_sets if rule["kind"] == "set" else t13.eval_ladders
    _, x = ev(con, rule)
    out = rows(rule, x, "t_start")
    out.append({"rule": rule["id"], "variant": "worst",
                **stats(x.assign(ret=x.ret_worst, profit=x.stake * x.ret_worst))})
    for lat in ("fast", "slow"):
        _, y = ev(con, {**rule, "lat": lat})
        out.append({"rule": rule["id"], "variant": lat, **stats(y)})
    if rule["kind"] == "ladder":
        out.append({"rule": rule["id"], "variant": "event_cl", **stats(x.assign(cluster=x.mkt_s.map(ckey)))})
        bad = audit_flags(con, x)
        ok = x[~bad]
        out.append({"rule": rule["id"], "variant": "audit_bad", **stats(x[bad])})
        out.append({"rule": rule["id"], "variant": "audit_ok", **stats(ok)})
        cost2 = ok.cost + ok.fee_exec
        r2 = (ok.ret + 1) * ok.cost / cost2 - 1
        out.append({"rule": rule["id"], "variant": "audit_ok_fee2x",
                    **stats(ok.assign(ret=r2, stake=ok.stake * cost2 / ok.cost, profit=ok.stake * cost2 / ok.cost * r2))})
        out.append({"rule": rule["id"], "variant": "audit_ok_event_cl", **stats(ok.assign(cluster=ok.mkt_s.map(ckey)))})
        for ft, g in ok.groupby("ftype"):
            out.append({"rule": rule["id"], "variant": "audit_ok_ftype", "value": ft, **stats(g)})
    return out








############################################################
# design_rows
############################################################
#
# The parse audit on the design ladder runs (V1 all, V2
# design): the base rule (gross0, base latency, net edge at
# the signal > 0, both legs filled) for every type and for
# path ladders, as recorded and audited, per day of each
# run's window (09_ladders_report.DAYS).
#
# Used by:
#   - main (below)
############################################################

def design_rows(con):
    meta = lad.fam_meta(con)
    out = []
    for era, window in (("v1", "all"), ("v2", "design")):
        x = lad.pair_returns(lad.read_parts(era, window, "execs"), meta)
        x = x[(x.crit == "gross0") & (x.lat == "base") & (x.edge_signal > 0) & (x.n_filled == 2)].reset_index(drop=True)
        bad = audit_flags(con, x)
        for scope, sel in (("Q2-pairs", x.ftype.notna()), ("Q2-path", x.ftype.isin(["path_up", "path_dn"]))):
            for variant, keep in (("", sel), ("_audit_ok", sel & ~bad), ("_audit_bad", sel & bad)):
                out.append({"rule": scope, "variant": f"design_{era}{variant}", **stats(x[keep], lad.DAYS[era])})
    return out








############################################################
# early_rows
############################################################
#
# The variants of a Q3 rule: the shared ones (the entry fee
# is its executed fee) and pit-only decisions.
#
# Used by:
#   - main (below)
############################################################

def early_rows(con, rule, panel):
    _, t = t13.eval_early(con, rule, panel)
    t = t.assign(cost=t.q + t.fee, fee_exec=t.fee)
    out = rows(rule, t, "t")
    out.append({"rule": rule["id"], "variant": "pit_only", **stats(t[t.pit.astype(bool)])})
    return out








############################################################
# main
############################################################
#
# Gate → every registered rule's variants, then the design
# audit → results/test_robustness.csv.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    if os.environ.get("STRUCT_TOUCH_TEST") != "1":
        sys.exit("14_test_robustness.py reads the test window: set STRUCT_TOUCH_TEST=1")
    con = open_con()


    # STEP 1: the event key of every market, and the panel
    # ====================================================
    ckey = con.execute(f"""
        SELECT mkt, coalesce(event_id, set_key,
                             'rd:' || category || ':' || strftime(to_timestamp(coalesce(resolved_epoch, tl_prod)), '%Y-%m-%d')) AS ckey
        FROM read_parquet('{MARKETS_PATH}')
    """).df().set_index("mkt").ckey
    early = importlib.import_module("11_early")
    panel = early.load_panel(con, "v2", window="test")
    panel["cluster"] = pd.factorize(panel.ckey)[0]


    # STEP 2: every rule's variants
    # =============================
    out = []
    for rule in t13.REGISTERED["rules"]:
        out += engine_rows(con, rule, ckey) if rule["kind"] in ("set", "ladder") else early_rows(con, rule, panel)
        log(f"{rule['id']}: done")
    out += design_rows(con)
    cols =["rule", "variant", "value", "trades", "events", "ret", "ret_lo", "ret_hi", "ret_usd", "profit_per_day",
            "stake_per_day", "top5_profit_share"]
    save(pd.DataFrame(out).reindex(columns=cols), "test_robustness")








if __name__ == "__main__":
    main()
