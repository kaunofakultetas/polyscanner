############################################################
#  [*] structure_v2/13_test — the ONE out-of-sample test
#
#  PRE-REGISTRATION — frozen 2026-10-11 16:50 UTC, before
#  any test-window data was read by this study (the engines
#  had only run their "design" windows, fills before
#  2026-07-01; 11_early.py read decisions before it). This
#  header and REGISTERED below are the record.
#
#  Test window: V2 decisions 2026-07-01 00:00 → 2026-10-01
#  00:00 UTC; outcomes from chain resolutions up to the
#  2026-10-10 export. Executions exactly as in design: fills
#  seen 15 s late, act 30 s after an opportunity appears,
#  every leg at its next real fill on the needed side within
#  60 s (Q3: next fill >= 30 s after the anchor, within 1 h),
#  the measured V2 taker fee (03_fees.py, design window
#  only) on every leg, conversion of complete No baskets.
#
#  Rules (design result: V1 2024-26 | V2 2026-04-28 → 06-30,
#  mean net return per $ per opportunity, 95% CI by event):
#    Q1-yes   yes basket, gross0 trigger, base latency, net
#             edge at the signal > 0       +5.5% [-5.2, 16.3]
#             | +3.4% [-3.8, 10.5]
#    Q1-yes-sweep  the same, only episodes whose legs all
#             filled within 2 s at the start (exploratory)
#             +4.6% [-0.6, 9.8] | +9.9% [-1.2, 20.9]
#    Q1-no    no basket (buy No on every fresh-bid leg,
#             convert), same trigger — the brief's over-round
#             hypothesis; FAILED design: -4.0% [-5.3, -2.8]
#             | +0.7% [-5.6, 6.9]
#    Q2-pairs ladder pair (No strict + Yes loose), gross0,
#             base, net edge > 0, every family type
#             +8.0% [0.6, 15.4] | +15.2% [1.2, 29.2]
#    Q2-path  the same, path ladders only (exploratory)
#             +7.3% [0.4, 14.2] | +17.7% [6.9, 28.5]
#    Q3-a..d  the four 11_early.py cells that passed its
#             design bar (t >= 3 pooled, > 0 in V1 2025+ and
#             in V2 design): buy No on a young longshot
#             Yes/No market — A1h 2-5c all +0.77% [0.28, 1.27],
#             A1h 2-5c neg-risk +0.82% [0.33, 1.30], A1h 2-5c
#             weather +1.11% [0.52, 1.71], A24h 2-5c binary
#             +2.19% [1.17, 3.21] (nested: one family)
#
#  Pass bar (per rule, stated in advance): the mean net
#  return per $1 staked per opportunity has a 95% CI
#  (clustered by event) whose LOWER bound is > 0, on >= 50
#  distinct events, AND the $-weighted mean (each trade at
#  the size that actually traded at its fills) is > 0.
#  Nine rules are tested; under the null ~0.2 false passes
#  are expected (one-sided 2.5% each), more if correlated.
#
#  Per rule the script reports: opportunities, distinct
#  events, net return per $ (plain and $-weighted, CI
#  clustered by event), holding time, capacity in USD/day,
#  and who already trades it (Q1/Q2: the first taker that
#  closed each opportunity, its latency and whether it is a
#  set-event wallet; Q3: the taker flow into the same token
#  in the hour after the decision).
#
#  The script refuses to run without STRUCT_TOUCH_TEST=1,
#  and checks that the engines' parameters are the
#  registered ones before it reads anything.
#
#  Outputs: results/test_results.csv (one row per rule),
#  results/test_by_group.csv (descriptive splits, not part
#  of the bar).
#
#  Run log (appended after the freeze, nothing above
#  changed): 2026-10-11 17:24 UTC the first run crashed in
#  the descriptive who_closes query (a DuckDB binder error)
#  after the engines had run and before any statistic was
#  printed or saved; that query was rewritten
#  (per-leg ASOF join, plus the strictly-after-start
#  variant) and the evaluation rerun at 17:31 on the same
#  engine outputs. Rules, bar and engines unchanged.
#  17:55 UTC: 07 / 09's set_meta / fam_meta took a group's
#  category (its fee rate) with any_value — arbitrary when a
#  set's legs span categories, so reruns moved a few Q1
#  trades (Q1-yes -1.09% vs -1.07%); replaced by the legs'
#  most common category and the evaluation rerun once more.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp -e OMP_NUM_THREADS=1 -e STRUCT_TOUCH_TEST=1 \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/structure_v2/13_test.py
############################################################


import importlib
import os
import subprocess
import sys

import numpy as np
import pandas as pd

from structure_lib import CACHE, MARKETS_PATH, STUDY, TEST_END, TEST_START, cluster_means, log, open_con, save

REGISTERED = {
    "frozen_utc": "2026-10-11T16:50:00Z",
    "bar": {"min_events": 50},
    "engine": {
        "06_sets": {"FRESH_S": 60, "WAIT_S": 60, "LATENCIES": {"base": (15, 30), "fast": (5, 10), "slow": (30, 60)},
                    "GROSS_TH": {"gross0": 1e-9, "gross1c": 0.01, "gross2c": 0.02, "gross5c": 0.05},
                    "DEAD_AFTER_S": 3600, "DEAD_PRICE": 0.05},
        "08_ladders": {"MAX_PAIRS": 400},
        "04_families": {"LISTED_TOGETHER": 7 * 86400, "GAME_RESOLVE_GAP": 6 * 3600},
        "10_early_tape": {"ACT_S": 30, "NEXT_WAIT_S": 3600, "WINDOW_S": 3600},
        "11_early": {"END_SLACK": 9 * 86400},
    },
    "rules": [
        {"id": "Q1-yes", "kind": "set", "basket": "yes", "crit": "gross0", "lat": "base", "min_edge": 0.0},
        {"id": "Q1-yes-sweep", "kind": "set", "basket": "yes", "crit": "gross0", "lat": "base", "min_edge": 0.0,
         "sweep_only": True},
        {"id": "Q1-no", "kind": "set", "basket": "no", "crit": "gross0", "lat": "base", "min_edge": 0.0},
        {"id": "Q2-pairs", "kind": "ladder", "crit": "gross0", "lat": "base", "min_edge": 0.0,
         "ftypes": ["date", "path_up", "path_dn", "strike_up", "strike_dn", "ou", "plus", "spread"]},
        {"id": "Q2-path", "kind": "ladder", "crit": "gross0", "lat": "base", "min_edge": 0.0, "ftypes": ["path_up", "path_dn"]},
        {"id": "Q3-a", "kind": "early", "rule": "no_longshot", "anchor": "A1h", "param": "0.02-0.05", "group": "all"},
        {"id": "Q3-b", "kind": "early", "rule": "no_longshot", "anchor": "A1h", "param": "0.02-0.05", "group": "negrisk"},
        {"id": "Q3-c", "kind": "early", "rule": "no_longshot", "anchor": "A1h", "param": "0.02-0.05", "group": "weather"},
        {"id": "Q3-d", "kind": "early", "rule": "no_longshot", "anchor": "A24h", "param": "0.02-0.05", "group": "binary"},
    ],
}

TEST_DAYS = (TEST_END - TEST_START) / 86400








############################################################
# check_params
############################################################
#
# The engines must run with the registered parameters:
# compares every registered constant with the module's.
#
# Used by:
#   - main (below)
############################################################

def check_params():
    for mod, params in REGISTERED["engine"].items():
        m = importlib.import_module(mod)
        for k, v in params.items():
            got = getattr(m, k)
            assert got == v, f"{mod}.{k} = {got!r}, registered {v!r}"








############################################################
# run_engines
############################################################
#
# The set and ladder engines on the test window, each as two
# single-threaded shards (even / odd buckets) — the study's
# 2-core budget; skipped when every test part exists.
#
# Used by:
#   - main (below)
############################################################

def run_engines():
    shards = [",".join(str(k) for k in range(i, 32, 2)) for i in (0, 1)]
    for script, out in (("06_sets.py", "sets_v2_test"), ("08_ladders.py", "ladders_v2_test")):
        if all(os.path.exists(f"{CACHE}/{out}/stats_b{k:02d}.parquet") for k in range(32)):
            continue
        log(f"running {script} v2 test (2 single-thread shards)")
        procs = [subprocess.Popen([sys.executable, f"{STUDY}/{script}", "v2", "test"], env={**os.environ, "STRUCT_BUCKETS": b})
                 for b in shards]
        assert all(p.wait() == 0 for p in procs), f"{script} failed"








############################################################
# read_parts
############################################################
#
# All parts of one kind of one engine's test run.
#
# Used by:
#   - eval_sets, eval_ladders (below)
############################################################

def read_parts(out, kind):
    d = f"{CACHE}/{out}"
    files = sorted(f for f in os.listdir(d) if f.startswith(kind + "_"))
    return pd.concat([pd.read_parquet(f"{d}/{f}") for f in files], ignore_index=True) if files else pd.DataFrame()








############################################################
# summary_row
############################################################
#
# The registered statistics of one rule's trades x (columns
# ret, stake, profit, hold_days, cluster): opportunities,
# events, mean net return per $ with its clustered CI, the
# $-weighted mean, median holding days, profit and stake per
# day, and the pass flag (>= 50 events, CI lower bound > 0,
# and the $-weighted mean > 0 — a rule that wins per trade
# but loses at capacity does not pass).
#
# Used by:
#   - eval_sets, eval_ladders, eval_early (below)
############################################################

def summary_row(rule, x, extra=None):
    row = {"rule": rule["id"], "opportunities": len(x)}
    x = x[np.isfinite(x.ret)]
    if len(x) == 0:
        return {**row, "trades": 0, "events": 0, "passed": False}
    m = cluster_means(x, [], "ret").iloc[0]
    w = cluster_means(x[np.isfinite(x.stake) & (x.stake > 0)], [], "ret", w="stake").iloc[0]
    row.update({"trades": len(x), "events": int(m.n_clusters), "ret": m["mean"], "ret_lo": m.lo, "ret_hi": m.hi,
                "ret_usd": w["mean"], "ret_usd_lo": w.lo, "ret_usd_hi": w.hi,
                "hold_days_med": x.hold_days.median(), "profit_per_day": x.profit.sum() / TEST_DAYS,
                "stake_per_day": x.stake.sum() / TEST_DAYS})
    row["passed"] = bool(row["events"] >= REGISTERED["bar"]["min_events"] and row["ret_lo"] > 0 and row["ret_usd"] > 0)
    return {**row, **(extra or {})}








############################################################
# eval_sets
############################################################
#
# A Q1 rule on the set engine's test executions: basket,
# criterion, latency, minimum net signal edge, optional
# category list, optional sweep-only (the episode's basket
# legs all filled within 2 s at its start — observable at
# the signal); costs, fees and returns exactly as
# 07_sets_report.exec_returns. Returns (summary, trades).
#
# Used by:
#   - main (below)
############################################################

def eval_sets(con, rule):
    rep = importlib.import_module("07_sets_report")
    x = rep.exec_returns(read_parts("sets_v2_test", "execs"), rep.set_meta(con))
    x = x[(x.basket == rule["basket"]) & (x.crit == rule["crit"]) & (x.lat == rule["lat"])
          & (x.edge_signal > rule["min_edge"]) & (x.n_filled > 0)]
    if rule.get("categories"):
        x = x[x.category.isin(rule["categories"])]
    if rule.get("sweep_only"):
        e = read_parts("sets_v2_test", "episodes")[["gid", "basket", "crit", "t_start", "span"]]
        x = x.merge(e.drop_duplicates(["gid", "basket", "crit", "t_start"]), on=["gid", "basket", "crit", "t_start"], how="left")
        x = x[x.span <= 2]
    return summary_row(rule, x, {"complete_share": x.complete.mean() if len(x) else np.nan}), x.reset_index(drop=True)








############################################################
# eval_ladders
############################################################
#
# A Q2 rule on the ladder engine's test executions:
# criterion, latency, minimum net signal edge, family types;
# both legs filled; as 09_ladders_report.pair_returns.
# Returns (summary, trades).
#
# Used by:
#   - main (below)
############################################################

def eval_ladders(con, rule):
    rep = importlib.import_module("09_ladders_report")
    x = rep.pair_returns(read_parts("ladders_v2_test", "execs"), rep.fam_meta(con))
    x = x[(x.crit == rule["crit"]) & (x.lat == rule["lat"]) & (x.edge_signal > rule["min_edge"])
          & x.ftype.isin(rule["ftypes"]) & (x.n_filled == 2)]
    return summary_row(rule, x, {"broken_share": (x.payoff < 1).mean() if len(x) else np.nan}), x.reset_index(drop=True)








############################################################
# eval_early
############################################################
#
# A Q3 cell on the test-window early-life panel, with
# 11_early.py's own panel, trade and return definitions.
#
# Used by:
#   - main (below)
############################################################

def eval_early(con, rule, panel):
    early = importlib.import_module("11_early")
    t = early.rule_trades(panel)
    t = t[(t.rule == rule["rule"]) & (t.anchor == rule["anchor"]) & (t.param == rule["param"])]
    if rule["group"] in ("negrisk", "binary"):
        t = t[t.neg_risk == (rule["group"] == "negrisk")]
    elif rule["group"] != "all":
        t = t[t.category == rule["group"]]
    size = np.where(t.tok == 1, t.nask_sz, t.nbid_sz)
    t = t.assign(ret=t.r, stake=size * (t.q + t.fee), hold_days=((t.t_res - t.t) / 86400).clip(lower=0))
    t["profit"] = t.stake * t.ret
    return summary_row(rule, t), t








############################################################
# who_closes
############################################################
#
# Who already trades a Q1 / Q2 rule: for each test-window
# opportunity (eps: eid, t_start, t_end) and its legs (ol:
# eid, condition_id, dir — the closing direction: buying Yes
# (+1) on the legs of a yes basket or a ladder's loose leg,
# selling Yes (-1) on a no basket's legs or a ladder's strict
# leg), the first taker fill in that direction within 10
# minutes of the start — an ASOF join per leg, then the
# earliest leg. Returns the closed share, median latency,
# the share closed while the opportunity was still visible,
# distinct closers, the top-10 closers' share, and the share
# closed by a wallet with a V2 design-window set event; once
# AT the start (the fill that opened the opportunity counts)
# and once strictly AFTER it (suffix _after: the next taker
# to act on what was left), as 12_arbitrageurs.closers.
# Addresses travel as 64-bit hashes; several takers in the
# same second count as the smallest hash, so reruns agree.
#
# Used by:
#   - main (below)
############################################################

def who_closes(con, eps, ol):
    if eps.empty:
        return {}
    con.register("q_raw", ol.merge(eps, on="eid"))


    # STEP 1: the taker tape of the opportunities' legs
    # =================================================
    con.execute("""CREATE OR REPLACE TEMP TABLE cmap AS
                   SELECT condition_id, row_number() OVER () AS c FROM (SELECT DISTINCT condition_id FROM q_raw)""")
    con.execute("CREATE OR REPLACE TEMP TABLE q AS SELECT r.eid, m.c, r.dir, r.t_start, r.t_end FROM q_raw r JOIN cmap m USING (condition_id)")
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE tk AS
        SELECT m.c, t.long1, t.epoch, min(hash(t.address)) AS taker
        FROM trades_v2 t JOIN cmap m USING (condition_id)
        WHERE t.role = 'taker' AND t.epoch >= {TEST_START} AND t.epoch < {TEST_END + 600}
        GROUP BY 1, 2, 3
    """)
    sw = set(con.execute(f"SELECT DISTINCT hash(address) AS h FROM read_parquet('{CACHE}/set_events_v2.parquet')").df().h)


    # STEP 2: first closing taker fill, at / after the start
    # ======================================================
    out = {}
    for suffix, op in (("", "<="), ("_after", "<")):
        x = con.execute(f"""
            SELECT q.eid, any_value(q.t_start) AS t_start, any_value(q.t_end) AS t_end,
                   min(tk.epoch - q.t_start) AS latency, first(tk.taker ORDER BY tk.epoch, tk.taker) AS taker
            FROM q ASOF JOIN tk ON q.c = tk.c AND q.dir = tk.long1 AND q.t_start {op} tk.epoch
            WHERE tk.epoch <= q.t_start + 600
            GROUP BY q.eid
        """).df()
        if x.empty:
            out[f"closed_share{suffix}"] = 0.0
            continue
        top = x.taker.value_counts()
        out.update({f"closed_share{suffix}": len(x) / len(eps), f"latency_med{suffix}": x.latency.median(),
                    f"closed_while_visible{suffix}": (x.latency <= x.t_end - x.t_start).mean(), f"closers{suffix}": len(top),
                    f"closers_top10_share{suffix}": top.head(10).sum() / len(x),
                    f"closed_by_set_wallet{suffix}": x.taker.isin(sw).mean()})
    con.execute("DROP TABLE tk")
    return out








############################################################
# who_early
############################################################
#
# Who already trades a Q3 rule: the taker flow that bought
# the SAME token of the same market in the hour after each
# decision (trades_v2 taker rows): $ per trade, distinct
# taker wallets, and the share of that $ from the 10 biggest
# of them.
#
# Used by:
#   - main (below)
############################################################

def who_early(con, t):
    if t.empty:
        return {}
    m = con.execute(f"SELECT mkt, condition_id FROM read_parquet('{MARKETS_PATH}')").df()
    d = t[["mkt", "t", "tok"]].drop_duplicates().merge(m, on="mkt")
    con.register("dec", d)
    f = con.execute(f"""
        SELECT d.mkt, d.t, x.address, sum(x.usd) AS usd
        FROM dec d JOIN trades_v2 x ON x.condition_id = d.condition_id AND x.epoch >= d.t AND x.epoch < d.t + 3600
             AND x.role = 'taker' AND x.direction = 'BUY' AND x.side = CASE WHEN d.tok = 1 THEN 'token1' ELSE 'token2' END
        WHERE x.epoch >= {TEST_START} AND x.epoch < {TEST_END + 3600}
        GROUP BY d.mkt, d.t, x.address
    """).df()
    if f.empty:
        return {"flow_usd_per_trade": 0.0, "flow_wallets": 0, "flow_top10_share": np.nan}
    w = f.groupby("address").usd.sum().sort_values(ascending=False)
    return {"flow_usd_per_trade": f.usd.sum() / len(d), "flow_wallets": len(w), "flow_top10_share": w.head(10).sum() / w.sum()}








############################################################
# breakdown
############################################################
#
# Descriptive split of one rule's test trades — NOT part of
# the pass bar: the clustered mean net return per $ and the
# $-weighted mean per value of each column in `cols`.
#
# Used by:
#   - main (below)
############################################################

def breakdown(rule, x, cols):
    x = x[np.isfinite(x.ret)]
    rows = []
    for c in cols:
        if x.empty or c not in x:
            continue
        m = cluster_means(x, [c], "ret")
        w = cluster_means(x[np.isfinite(x.stake) & (x.stake > 0)], [c], "ret", w="stake")[[c, "mean"]]
        rows.append(m.merge(w.rename(columns={"mean": "ret_usd"}), on=c, how="left")
                    .rename(columns={c: "value"}).assign(rule=rule["id"], split=c))
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()








############################################################
# main
############################################################
#
# Gate → parameter check → engines on the test window →
# every registered rule → results/test_results.csv, and the
# descriptive splits → results/test_by_group.csv.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    if REGISTERED is None or os.environ.get("STRUCT_TOUCH_TEST") != "1":
        sys.exit("13_test.py: not frozen / STRUCT_TOUCH_TEST not set")
    check_params()
    con = open_con()
    run_engines()
    early = importlib.import_module("11_early")
    panel = early.load_panel(con, "v2", window="test")
    panel["cluster"] = pd.factorize(panel.ckey)[0]
    rows, by = [], []
    for rule in REGISTERED["rules"]:
        if rule["kind"] == "set":
            r, x = eval_sets(con, rule)
            x["eid"] = np.arange(len(x))
            lg = con.execute(f"""SELECT g.gid, m.condition_id FROM read_parquet('{CACHE}/groups.parquet') g
                                 JOIN read_parquet('{MARKETS_PATH}') m USING (mkt) WHERE g.kind = 'set'""").df()
            ol = x[["eid", "gid"]].merge(lg, on="gid")[["eid", "condition_id"]].assign(dir=1 if rule["basket"] == "yes" else -1)
            rows.append({**r, **who_closes(con, x.assign(t_end=x.t_start + x.dur)[["eid", "t_start", "t_end"]], ol)})
            by.append(breakdown(rule, x, ["category", "complete"]))
        elif rule["kind"] == "ladder":
            r, x = eval_ladders(con, rule)
            x["eid"] = np.arange(len(x))
            cid = con.execute(f"SELECT mkt, condition_id FROM read_parquet('{MARKETS_PATH}')").df().set_index("mkt").condition_id
            ol = pd.concat([pd.DataFrame({"eid": x.eid, "condition_id": x.mkt_s.map(cid), "dir": -1}),
                            pd.DataFrame({"eid": x.eid, "condition_id": x.mkt_l.map(cid), "dir": 1})])
            rows.append({**r, **who_closes(con, x.assign(t_end=x.t_start + x.dur)[["eid", "t_start", "t_end"]], ol)})
            by.append(breakdown(rule, x, ["ftype", "category"]))
        else:
            r, x = eval_early(con, rule, panel)
            rows.append({**r, **who_early(con, x)})
            by.append(breakdown(rule, x, ["category"]))
        log(f"{rule['id']}: done")
    save(pd.DataFrame(rows), "test_results")
    save(pd.concat(by, ignore_index=True), "test_by_group", echo=False)








if __name__ == "__main__":
    main()
