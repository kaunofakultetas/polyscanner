############################################################
#  [*] 01_markets — the study market table
#
#  One row per market the V1 catalog (markets_v) or the
#  production pipeline (markets_v2) knows, with a dense int
#  id. Facts every later stage needs:
#
#    payoff1     what one token1 paid: 1 / 0 from the exact
#                payout vectors, 0.5 for a [1, 1] (50-50)
#                resolution; NULL = unresolved. markets_v2
#                first (it also resolves V1-era markets the
#                catalog snapshot missed), then the catalog
#    category    the production category; crypto up/down
#                carries its window (ud_h: 5m, 15m, 1h, 4h,
#                1d, other)
#    ud_sample   up/down markets in the 1-in-UD_SAMPLE hash
#                sample the tape keeps
#    eid         event cluster (makers_common header): the
#                catalog event, else the neg-risk market,
#                else category × resolution hour; up/down by
#                window end
#    eid_day     category × resolution day (robustness)
#    end_epoch   the SCHEDULED end, known ex ante: the up/
#                down window end, the catalog end_date (for
#                sports games: the start time), else the last
#                date the question names; NULL when none
#    first_epoch / last_epoch  the market's first / last
#                fill (production MarketStats, V1 + V2)
#    res_epoch   the exact chain resolution time (production
#                pipeline, resolutions from 2026-04-02 on)
#    res_t       the resolution time used everywhere:
#                res_epoch, else the last fill (the brief's
#                proxy for V1-era resolutions)
#
#    cache/markets.parquet, results/markets_summary.csv
#
#    python3 /research/makers_v2/01_markets.py
############################################################


import re

import numpy as np
import pandas as pd

from makers_common import study_connect, log, save, MARKETS_PATH, UPDOWN, UD_SAMPLE

MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
     "december"])}
MONTH_RE = "(january|february|march|april|may|june|july|august|september|october|november|december)"

# date forms in question texts, most specific first; each
# match yields (year or None, month, day or None)
DATE_PATTERNS = [
    (re.compile(r"(\d{4})-(\d{2})-(\d{2})"), lambda m: (int(m[1]), int(m[2]), int(m[3]))),
    (re.compile(MONTH_RE + r" (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})"), lambda m: (int(m[3]), MONTHS[m[1]], int(m[2]))),
    (re.compile(MONTH_RE + r" (\d{1,2})(?:st|nd|rd|th)?\b"), lambda m: (None, MONTHS[m[1]], int(m[2]))),
    (re.compile(MONTH_RE + r",? (\d{4})"), lambda m: (int(m[2]), MONTHS[m[1]], None)),
    (re.compile(r"\b(?:in|by|end of|during|through) " + MONTH_RE + r"\b"), lambda m: (None, MONTHS[m[1]], None)),
    (re.compile(r"\b(?:in|by|end of|during|through) (20\d{2})\b"), lambda m: (int(m[1]), 12, 31)),
    (re.compile(r"\bbefore (20\d{2})\b"), lambda m: (int(m[1]) - 1, 12, 31)),
]

# a scheduled day ends at 23:59 US Eastern ≈ 04:00 UTC of
# the next day
DAY_END_S = 86400 + 4 * 3600








############################################################
# question_end
############################################################
#
# The scheduled end a question text names, as a UTC epoch
# (the parser of research/insiders_v2/01_markets.py): the
# LAST date mentioned ("between June 22 and June 28" → June
# 28), a bare month → its last day, a missing year → the
# first year that puts the date no earlier than 30 days
# before the market's first fill. None when no date form
# matches.
#
# Used by:
#   - main (below)
############################################################

def question_end(question, first_epoch):
    text = (question or "").lower()
    best = None
    for pattern, parse in DATE_PATTERNS:
        for m in pattern.finditer(text):
            year, month, day = parse(m)
            if not 1 <= month <= 12 or (day is not None and not 1 <= day <= 31):
                continue
            if best is None or m.end() > best[0]:
                best = (m.end(), year, month, day)
        if best is not None:
            break
    if best is None:
        return None
    _, year, month, day = best
    start = pd.Timestamp(int(first_epoch), unit="s", tz="UTC") if pd.notna(first_epoch) else None
    years = [year] if year else ([start.year, start.year + 1] if start is not None else [])
    for y in years:
        try:
            if day is None:
                end = pd.Timestamp(year=y, month=month, day=1, tz="UTC") + pd.offsets.MonthEnd(0)
            else:
                end = pd.Timestamp(year=y, month=month, day=day, tz="UTC")
        except ValueError:
            return None
        epoch = int(end.timestamp()) + DAY_END_S
        if year or start is None or epoch >= start.timestamp() - 30 * 86400:
            return epoch
    return None








############################################################
# main
############################################################
#
# Catalog ∪ production markets → payoff, category, window,
# cluster, scheduled end, the up/down sample flag →
# cache/markets.parquet, with a coverage summary per
# category × era.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()


    # STEP 1: one row per condition id from both market lists
    # =======================================================
    con.execute(f"""
        CREATE TEMP TABLE mk AS
        WITH v1 AS (
            SELECT condition_id, any_value(question) AS q1, any_value(event_id) AS e1, bool_or(neg_risk) AS nr1,
                   any_value(category) AS c1, max(end_date) AS end1, any_value(win1)::DOUBLE AS w1,
                   min(created_at) AS created1, any_value(updown_horizon) AS h1, any_value(slug) AS slug1
            FROM markets_v GROUP BY condition_id
        )
        SELECT condition_id,
               coalesce(nullif(v2.question, ''), v1.q1, '') AS question,
               coalesce(nullif(v2.category, ''), v1.c1, 'other') AS category,
               coalesce(nullif(v2.updown_horizon, ''), nullif(v1.h1, '')) AS ud_h_raw,
               coalesce(v2.neg_risk, v1.nr1, false) AS neg_risk,
               coalesce(nullif(v2.event_id, ''), nullif(v1.e1::VARCHAR, '')) AS event_key,
               nullif(v2.neg_risk_market_id, '') AS nrm_key,
               CASE v2.payout WHEN '[1, 0]' THEN 1.0 WHEN '[0, 1]' THEN 0.0 WHEN '[1, 1]' THEN 0.5 ELSE v1.w1 END
                   AS payoff1,
               epoch(v2.resolved_at)::BIGINT AS res_epoch,
               epoch(v2.updown_end)::BIGINT AS ud_end,
               epoch(coalesce(v1.end1, v2.end_date))::BIGINT AS end_catalog,
               epoch(v2.first_at)::BIGINT AS first_epoch,
               epoch(v2.last_at)::BIGINT AS last_epoch,
               epoch(coalesce(v2.created_at, v1.created1))::BIGINT AS created_epoch,
               coalesce(v2.maker_volume_usd, 0) AS maker_volume,
               coalesce(v2.maker_fills, 0) AS maker_fills,
               (hash(condition_id) % {UD_SAMPLE}) = 0 AS hash_pick
        FROM markets_v2 v2 FULL OUTER JOIN v1 USING (condition_id)
    """)
    df = con.execute("SELECT * FROM mk ORDER BY condition_id").df()
    log(f"markets: {len(df):,}; resolved {df.payoff1.notna().sum():,}; with chain resolution time "
        f"{df.res_epoch.notna().sum():,}")


    # STEP 2: up/down windows and the sample
    # ======================================
    df["updown"] = df.category == UPDOWN
    raw = df.ud_h_raw.fillna("").str.lower()
    df["ud_h"] = np.where(df.updown, np.where(raw.isin(["5m", "15m", "1h", "4h", "1d"]), raw, "other"), "")
    df["ud_sample"] = df.updown & df.hash_pick


    # STEP 3: ex-ante scheduled end — the up/down window
    # end, the catalog, else the question
    # ==================================================
    need = df.end_catalog.isna() & ~df.updown
    parsed = [question_end(q, f) for q, f in zip(df.question[need], df.first_epoch[need])]
    df["end_question"] = pd.Series(parsed, index=df.index[need], dtype="float64").reindex(df.index)
    df["end_epoch"] = df.ud_end.where(df.updown).fillna(df.end_catalog).fillna(df.end_question)
    df["end_src"] = np.where(df.updown & df.ud_end.notna(), "window",
                             np.where(df.end_catalog.notna(), "catalog",
                                      np.where(df.end_question.notna(), "question", "")))


    # STEP 4: dense ids, the resolution time used, clusters
    # =====================================================
    df["mid"] = np.arange(len(df), dtype=np.int32)
    df["res_t"] = df.res_epoch.fillna(df.last_epoch).where(df.payoff1.notna())
    res_dt = pd.to_datetime(df.res_t.fillna(df.last_epoch), unit="s", utc=True)
    hour_key = "h:" + df.category + ":" + res_dt.dt.strftime("%Y-%m-%d %H").fillna("na:" + df.condition_id)
    day_key = "d:" + df.category + ":" + res_dt.dt.strftime("%Y-%m-%d").fillna("na:" + df.condition_id)
    ud_end = pd.to_datetime(df.end_epoch, unit="s", utc=True).dt.strftime("%Y-%m-%d %H:%M")
    ud_key = "u:" + ud_end.fillna(hour_key)
    key = np.where(df.updown, ud_key,
                   np.where(df.event_key.notna(), "e:" + df.event_key.fillna(""),
                            np.where(df.nrm_key.notna(), "n:" + df.nrm_key.fillna(""), hour_key)))
    df["eid"] = pd.util.hash_array(np.asarray(key, dtype=object)).astype(np.int64)
    df["eid_day"] = pd.util.hash_array(np.asarray(day_key, dtype=object)).astype(np.int64)
    df = df.drop(columns=["event_key", "nrm_key", "end_question", "ud_h_raw", "hash_pick", "ud_end"])
    df.to_parquet(MARKETS_PATH, index=False)
    log(f"wrote {MARKETS_PATH}")


    # STEP 5: coverage summary per category × era
    # ===========================================
    v2era = df.last_epoch >= 1777377000
    summary = df.assign(v2era=v2era).groupby(["category", "v2era"]).agg(
        markets=("mid", "size"), resolved=("payoff1", lambda s: s.notna().mean()),
        half=("payoff1", lambda s: (s == 0.5).mean()), res_time=("res_epoch", lambda s: s.notna().mean()),
        end_known=("end_src", lambda s: (s != "").mean()), end_catalog=("end_src", lambda s: (s == "catalog").mean()),
        ud_sample=("ud_sample", "sum"), volume_m=("maker_volume", lambda s: s.sum() / 1e6),
        fills_m=("maker_fills", lambda s: s.sum() / 1e6), events=("eid", "nunique")).reset_index()
    save(summary, "markets_summary")








if __name__ == "__main__":
    main()
