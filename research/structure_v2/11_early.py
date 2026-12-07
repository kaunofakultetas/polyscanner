############################################################
#  [*] structure_v2/11_early — Q3: a market's early life
#
#  Are prices in a market's first hours worse calibrated or
#  biased compared with later in life, by category — and
#  does a simple rule acting early survive the fee out of
#  sample? Reads 10_early_tape.py's anchor snapshots (A10m
#  … A7d after the first fill) for DESIGN data only:
#    v1 — markets first traded on the V1 tape, decisions
#         before the V2 switch
#    v2 — markets first traded on V2, decisions before
#         2026-07-01
#
#  Decision price at anchor t (window w = min(h, 1 h)):
#  the point-in-time mid (last ask + last bid fill, both in
#  [t - w, t)) when it exists, else the window VWAP; no
#  fill in the window = no price. A row needs the market
#  alive at t (t < resolution: chain time, else the last
#  fill — the brief's proxy) and a known outcome.
#
#  Censoring: V2 markets are resolved only up to 2026-10-10,
#  and an early Yes resolves sooner than a No — keeping
#  "whatever resolved" would over-sample Yes. V2 rows are
#  kept only when the scheduled end (catalog end_date, else
#  the latest date named in the question) is <= 2026-10-01,
#  or, for sports with no date, unconditionally (a game
#  resolves within days whatever the result).
#
#  Tables:
#    early_calib       — per era × anchor × category (and ×
#                        question type: Yes/No "… by <date>?",
#                        other Yes/No, not Yes/No): n, events,
#                        Brier vs base rate, the recalibration
#                        slope b / intercept a (clustered), Yes
#                        bias mean(p - y) on Yes/No markets
#    early_calib_pit   — the same on rows priced by the point-
#                        in-time mid only (no window VWAP), and
#                        early_calib_pit_year: by calendar year
#                        (is the early bias shrinking?)
#    early_calib_panel — the same on a balanced panel (a
#                        price at A1h, A24h and A7d; it keeps
#                        only markets still trading at A7d, so
#                        early-resolving Yes are under-sampled)
#    early_cells       — the rule scan (every cell, design):
#                        fade (and follow) the move since the
#                        open; buy No on young longshot Yes/No
#                        markets (and the Yes mirror); buy No on
#                        every young Yes/No market (the Yes
#                        bias: 5-95c and 35-65c); buy No on young
#                        "… by <date>?" markets — net return per
#                        $ at the NEXT real fill >= 30 s after
#                        t, fee on entry, held to resolution
#    early_selected    — cells passing the design bar
#    early_top_cells(_pit) — the 25 best-t cells, and the same
#                        cells on point-in-time-priced rows only
#
#  Selection bar (design, fee included): >= 200 trades and
#  >= 100 events, clustered t >= 3, mean > 0 in BOTH V1
#  (2025+) and V2 design. Every cell scanned is counted.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/structure_v2/11_early.py
############################################################


import calendar
import datetime as dt
import importlib
import os
import re

import numpy as np
import pandas as pd

from fees_lib import fee_per_token, schedule_source
from structure_lib import (CACHE, MARKETS_PATH, RESOLVE_BY, TEST_END, TEST_START, V2_START, cluster_means, log,
                           open_con, recal_fit, save)

fam = importlib.import_module("04_families")

ANCHORS = ["A10m", "A1h", "A6h", "A24h", "A3d", "A7d"]
PANEL = ["A1h", "A24h", "A7d"]
RULE_ANCHORS = ["A1h", "A6h", "A24h"]

# V2 rows need a scheduled end at least this long before the
# resolution edge
END_SLACK = 9 * 86400

V1_RECENT = 1735689600  # 2025-01-01: the V1 half used for selection

# days of each scanned half (capacity per day)
ERA_DAYS = {"v1": (V2_START - V1_RECENT) / 86400, "v2": (TEST_START - V2_START) / 86400}

# rule grid
FADE_DELTAS = [0.05, 0.10, 0.20]
LONG_BINS = [(0.02, 0.05), (0.05, 0.10), (0.10, 0.20), (0.20, 0.35)]
BYDATE_BIN = (0.05, 0.50)
YESNO_BINS = [(0.05, 0.95), (0.35, 0.65)]

# selection bar
MIN_TRADES, MIN_EVENTS, MIN_T = 200, 100, 3.0

ISO_RE = re.compile(r"\b(20\d\d)-(\d\d)-(\d\d)\b")
MDY_RE = re.compile(rf"\b(?P<mon>{fam.MON_RE})\.? (?P<day>\d{{1,2}})(?:st|nd|rd|th)?(?:,? (?P<year>20\d\d))?\b")
MON_ONLY_RE = re.compile(rf"\b(?:in|end of|during) (?P<mon>{fam.MON_RE})(?: (?P<year>20\d\d))?\b")
YEAR_RE = re.compile(r"\b(?P<kw>before |in |by |of )?(?P<year>20\d\d)\b")








############################################################
# question_end
############################################################
#
# The latest date a question names, as a UTC epoch (end of
# that day / month / year), or NaN: ISO dates, "<Month>
# <day>[, <year>]", "in / end of <Month> [<year>]", and a
# bare year ("before 2027" is the end of 2026). A missing
# year is the first occurrence on or after the market's
# first fill - 1 day.
#
# Used by:
#   - load_panel (below)
############################################################

def question_end(q, t0):
    q = " ".join(str(q).lower().split())
    a = dt.datetime.fromtimestamp(t0 - 86400, dt.timezone.utc)
    ends = []
    for m in ISO_RE.finditer(q):
        try:
            ends.append(dt.datetime(int(m[1]), int(m[2]), int(m[3]), 23, 59, 59, tzinfo=dt.timezone.utc))
        except ValueError:
            pass
    for rx, has_day in ((MDY_RE, True), (MON_ONLY_RE, False)):
        for m in rx.finditer(q):
            mon = fam.MONTHS[m.group("mon")]
            if has_day and int(m.group("day")) < 1:
                continue
            y = int(m.group("year")) if m.group("year") else a.year
            for _ in range(2):
                last = calendar.monthrange(y, mon)[1]
                d = min(int(m.group("day")), last) if has_day else last
                e = dt.datetime(y, mon, d, 23, 59, 59, tzinfo=dt.timezone.utc)
                if m.group("year") or e >= a:
                    ends.append(e)
                    break
                y += 1
    for m in YEAR_RE.finditer(q):
        y = int(m.group("year")) - (1 if (m.group("kw") or "").strip() == "before" else 0)
        ends.append(dt.datetime(y, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc))
    return max(ends).timestamp() if ends else np.nan








############################################################
# load_panel
############################################################
#
# The rows of one era and window (design: decisions before
# the V2 switch for v1, before TEST_START for v2; test: v2
# decisions in [TEST_START, TEST_END) — read only by
# 13_test.py) with outcome, decision price,
# move since the open, execution prices and the filters of
# the header. Adds: p (decision price), pit flag, move, the
# next-fill buy prices q1 (token1) / q2 (token2), and the
# cluster key ckey — the event, else the neg-risk set, else
# (category, resolution day): V2 chain-only markets carry no
# event, so their same-day markets (a game's moneyline,
# lines and props) share one deliberately wide cluster.
#
# Used by:
#   - main (below)
#   - 13_test.py
############################################################

def load_panel(con, era, window="design"):
    if window == "test":
        tmin, tmax = TEST_START, TEST_END
    else:
        tmin, tmax = 0, (V2_START if era == "v1" else TEST_START)
    df = con.execute(f"""
        SELECT e.*, m.category, coalesce(m.atype_cat, m.atype_q) AS atype, m.neg_risk, m.win1, m.question,
               m.end_epoch, coalesce(m.resolved_epoch, m.tl_prod) AS t_res, m.src,
               coalesce(m.event_id, m.set_key,
                        'rd:' || m.category || ':' || strftime(to_timestamp(coalesce(m.resolved_epoch, m.tl_prod)), '%Y-%m-%d')) AS ckey,
               s.t0
        FROM read_parquet('{CACHE}/early_{era}.parquet') e
        JOIN read_parquet('{MARKETS_PATH}') m USING (mkt)
        JOIN read_parquet('{CACHE}/tape_stats_{era}.parquet') s USING (mkt)
        WHERE e.t >= {tmin} AND e.t < {tmax} AND e.t < coalesce(m.resolved_epoch, m.tl_prod) AND m.win1 IS NOT NULL
          AND coalesce(m.resolved_epoch, m.tl_prod) <= {RESOLVE_BY}
    """).df()


    # STEP 1: decision price — pit mid, else window VWAP
    # ==================================================
    # the ASOF LEFT JOINs hand back nullable ints (pd.NA)
    num = ["h", "t", "t0", "p_open", "p_first", "ask_t", "ask_p", "bid_t", "bid_p", "vwap_w", "last_t", "last_p", "cum_usd",
           "cum_fills", "nask_t", "nask_p", "nask_sz", "nbid_t", "nbid_p", "nbid_sz", "win1", "end_epoch", "t_res"]
    df[num] = df[num].astype("float64")
    w = np.minimum(df.h, 3600)
    both = (df.ask_t >= df.t - w) & (df.bid_t >= df.t - w)
    df["pit"] = both
    df["p"] = np.where(both, (df.ask_p + df.bid_p) / 2, df.vwap_w)
    df = df[df.p.notna()].copy()
    df["move"] = df.p - df.p_open
    bydate = df.question.str.lower().str.contains(r"\b(?:by|before) ", regex=True, na=False)
    df["qtype"] = np.where(df.atype != "yes_no", "not_yes_no", np.where(bydate, "yes_no_bydate", "yes_no_other"))
    df["q1"] = df.nask_p
    df["q2"] = 1 - df.nbid_p
    df["era"] = era


    # STEP 2: V2 censoring control — scheduled end known and
    # early enough, or a sports market without a date
    # ======================================================
    if era == "v2":
        qe = {mkt: question_end(q, t0) for mkt, q, t0 in df[["mkt", "question", "t0"]].drop_duplicates("mkt").itertuples(index=False)}
        df["end_sched"] = df.end_epoch.fillna(df.mkt.map(qe))
        keep = (df.end_sched <= RESOLVE_BY - END_SLACK) | (df.end_sched.isna() & (df.category == "sports"))
        log(f"v2 censoring control keeps {keep.mean():.1%} of rows")
        df = df[keep].copy()
    return df








############################################################
# calib_rows
############################################################
#
# One calibration row per group of `df`: n, events, Brier,
# base-rate Brier, slope / intercept (clustered), and the
# Yes bias on Yes/No markets.
#
# Used by:
#   - main (below)
############################################################

def calib_rows(df, by):
    rows = []
    for key, g in df.groupby(by, observed=True):
        f = recal_fit(g.p, g.win1, g.cluster)
        yn = g[g.atype == "yes_no"].assign(d=lambda x: x.p - x.win1)
        bias = cluster_means(yn, [], "d") if len(yn) >= 50 else pd.DataFrame([{"mean": np.nan, "lo": np.nan, "hi": np.nan}])
        base = g.win1.mean()
        rows.append(dict(zip(by, key if isinstance(key, tuple) else (key,)),
                         n=len(g), events=g.cluster.nunique(), pit_share=g.pit.mean(),
                         brier=((g.p - g.win1) ** 2).mean(), brier_clim=base * (1 - base),
                         a=f["a"], a_se=f["a_se"], b=f["b"], b_se=f["b_se"],
                         yes_bias=bias["mean"].iloc[0], yes_bias_lo=bias["lo"].iloc[0], yes_bias_hi=bias["hi"].iloc[0],
                         n_yes_no=len(yn)))
    return pd.DataFrame(rows)








############################################################
# rule_trades
############################################################
#
# Every (cell, trade) of the rule grid on one panel: the
# token bought, its next-fill price q, the payoff and the
# net return per $ r = (payoff - q - fee) / (q + fee).
# Cells: rule × anchor × parameter × group (pooled and each
# category; neg-risk vs binary for the longshot rules).
#
# Used by:
#   - main (below)
#   - 13_test.py
############################################################

def rule_trades(df):
    d = df[df.anchor.isin(RULE_ANCHORS)]
    out = []


    # STEP 1: fade the move since the open — and its mirror,
    # follow it (added after the fade cells came back
    # strongly negative on V1; both are counted as scanned)
    # ======================================================
    for delta in FADE_DELTAS:
        up, dn = d[d.move >= delta], d[d.move <= -delta]
        out.append(pd.concat([up.assign(tok=2), dn.assign(tok=1)]).assign(rule="fade", param=f"{delta:.2f}"))
        out.append(pd.concat([up.assign(tok=1), dn.assign(tok=2)]).assign(rule="follow", param=f"{delta:.2f}"))


    # STEP 2: buy No / Yes on young longshot Yes/No markets
    # =====================================================
    yn = d[d.atype == "yes_no"]
    for lo, hi in LONG_BINS:
        b = yn[(yn.p >= lo) & (yn.p < hi)]
        out.append(b.assign(tok=2, rule="no_longshot", param=f"{lo:.2f}-{hi:.2f}"))
        out.append(b.assign(tok=1, rule="yes_longshot", param=f"{lo:.2f}-{hi:.2f}"))


    # STEP 2.1: buy No on every young Yes/No market — the Yes
    # bias itself (whole range, and the mid range where the
    # favorite-longshot bias is not the story)
    for lo, hi in YESNO_BINS:
        b = yn[(yn.p >= lo) & (yn.p < hi)]
        out.append(b.assign(tok=2, rule="no_yesno", param=f"{lo:.2f}-{hi:.2f}"))


    # STEP 3: buy No on young "… by <date>?" markets
    # ==============================================
    bydate = yn[yn.question.str.lower().str.contains(r"\b(?:by|before) ", regex=True, na=False)
                & (yn.p >= BYDATE_BIN[0]) & (yn.p < BYDATE_BIN[1])]
    out.append(bydate.assign(tok=2, rule="no_bydate", param=f"{BYDATE_BIN[0]:.2f}-{BYDATE_BIN[1]:.2f}"))
    t = pd.concat(out, ignore_index=True)


    # STEP 4: execution at the next real fill, fee on entry
    # =====================================================
    t["q"] = np.where(t.tok == 1, t.q1, t.q2)
    t = t[t.q.notna() & (t.q > 0.005) & (t.q < 0.995)].copy()
    t["payoff"] = np.where(t.tok == 1, t.win1, 1 - t.win1)
    t["fee"] = 0.0
    for c, g in t.groupby("category"):
        t.loc[g.index, "fee"] = fee_per_token(g.q.to_numpy(), c)
    t["r"] = (t.payoff - t.q - t.fee) / (t.q + t.fee)
    t["r_gross"] = t.payoff / t.q - 1
    return t








############################################################
# scan
############################################################
#
# Cell statistics over the design trades: pooled (V1 2025+
# and V2 design) clustered mean and t, the same per half,
# the capacity per half (USD per day at the next fill's
# size) and the selection flag. Groups: 'all', each
# category, and neg-risk / binary for the longshot rules.
#
# Used by:
#   - main (below)
############################################################

def scan(t):
    t = t[(t.era == "v2") | (t.t >= V1_RECENT)].copy()
    frames = [t.assign(group="all"), t.assign(group=t.category)]
    ls = t[t.rule.isin(["no_longshot", "yes_longshot"])]
    frames.append(ls.assign(group=np.where(ls.neg_risk, "negrisk", "binary")))
    x = pd.concat(frames, ignore_index=True)
    keys = ["rule", "anchor", "param", "group"]
    pooled = cluster_means(x, keys, "r").rename(columns={"mean": "r", "lo": "r_lo", "hi": "r_hi", "n_clusters": "events"})
    pooled["t"] = pooled.r / pooled.se
    gross = cluster_means(x, keys, "r_gross")[["mean"]].rename(columns={"mean": "r_gross"})
    halves = cluster_means(x, keys + ["era"], "r").pivot_table(index=keys, columns="era", values=["mean", "n_clusters"])
    halves.columns = [f"{a}_{b}" for a, b in halves.columns]
    out = pd.concat([pooled, gross], axis=1).merge(halves.reset_index(), on=keys, how="left")
    size = np.where(x.tok == 1, x.nask_sz, x.nbid_sz)
    x = x.assign(stake=size * (x.q + x.fee))
    cap = x.groupby(keys + ["era"]).stake.sum().unstack("era")
    for era in cap.columns:
        cap[era] = cap[era] / ERA_DAYS[era]
    cap.columns = [f"stake_per_day_{c}" for c in cap.columns]
    out = out.merge(cap.reset_index(), on=keys, how="left")
    out["selected"] = ((out.n >= MIN_TRADES) & (out.events >= MIN_EVENTS) & (out.t >= MIN_T)
                       & (out.get("mean_v1", 0) > 0) & (out.get("mean_v2", 0) > 0))
    return out








############################################################
# main
############################################################
#
# Panels → calibration tables → rule scan → selection.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()
    log(f"fees: {schedule_source()}")
    eras = [e for e in ("v1", "v2") if os.path.exists(f"{CACHE}/early_{e}.parquet")]
    df = pd.concat([load_panel(con, e) for e in eras], ignore_index=True)
    df["cluster"] = pd.factorize(df.ckey)[0]
    df["anchor"] = pd.Categorical(df.anchor, ANCHORS, ordered=True)
    log(f"panel: {len(df):,} rows, {df.mkt.nunique():,} markets")


    # STEP 1: calibration by anchor and category
    # ==========================================
    cal = pd.concat([calib_rows(df, ["era", "anchor"]).assign(category="ALL"),
                     calib_rows(df, ["era", "anchor", "category"]),
                     calib_rows(df, ["era", "anchor", "qtype"]).rename(columns={"qtype": "category"})], ignore_index=True)
    save(cal, "early_calib")
    pit = df[df.pit]
    save(calib_rows(pit.assign(year=pd.to_datetime(pit.t, unit="s").dt.year), ["era", "year", "anchor"]), "early_calib_pit_year")
    save(pd.concat([calib_rows(pit, ["era", "anchor"]).assign(category="ALL"),
                    calib_rows(pit, ["era", "anchor", "category"]),
                    calib_rows(pit, ["era", "anchor", "qtype"]).rename(columns={"qtype": "category"})], ignore_index=True),
         "early_calib_pit", echo=False)
    piv = df[df.anchor.isin(PANEL)].pivot_table(index="mkt", columns="anchor", values="p", observed=True)
    bal = df[df.mkt.isin(piv.dropna().index) & df.anchor.isin(PANEL)]
    save(pd.concat([calib_rows(bal, ["era", "anchor"]).assign(category="ALL"),
                    calib_rows(bal, ["era", "anchor", "category"])], ignore_index=True), "early_calib_panel")


    # STEP 2: the rule scan on design data
    # ====================================
    t = rule_trades(df)
    cells = scan(t)
    save(cells, "early_cells", echo=False)
    log(f"rule scan: {len(cells)} cells, {int(cells.selected.sum())} selected")
    save(cells[cells.selected], "early_selected")
    top = cells[(cells.n >= MIN_TRADES) & (cells.events >= MIN_EVENTS)].sort_values("t", ascending=False).head(25)
    save(top, "early_top_cells")


    # STEP 3: robustness of the top cells — decision price from
    # the point-in-time mid only (no window VWAP)
    # =========================================================
    tp = t[t.pit]
    rob = scan(tp)
    keys = ["rule", "anchor", "param", "group"]
    save(top[keys].merge(rob, on=keys, how="left"), "early_top_cells_pit")








if __name__ == "__main__":
    main()
