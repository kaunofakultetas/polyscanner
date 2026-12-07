############################################################
#  [*] 01_markets — map crypto up/down markets to windows
#
#  First script of the crypto_updown study. Turns every
#  markets_v row of category 'crypto_updown' that is a
#  CRYPTO asset (stocks, FX and approval "up or down"
#  markets share the category and are dropped) into one row
#  with asset, horizon and the window [start, end) in epoch
#  seconds, then writes cache/markets.parquet and the
#  coverage table results/coverage_markets.csv.
#
#  Slug families (census 2026-09-27):
#
#    <a>-updown-<5m|15m|4h>-<epoch>   epoch = window start
#    <a>-up-or-down-15m-<epoch>       Sep–Oct 2025 15m slugs
#    <name>-up-or-down-<month>-<d>[-<yyyy>]-<h><am|pm>-et
#                                     hourly, time in title
#    <name>-up-or-down-on-<month>-<d>[-<yyyy>]
#                                     daily ("on <date>?")
#
#  Every window start parsed from a slug epoch is checked
#  against the ET time printed in the question; hourly and
#  daily windows come from the question (ET → UTC with DST).
#  The DAILY window here is provisional (noon ET the day
#  before → noon ET that day); 04_validate.py tests it.
############################################################


import re
import sys
import zoneinfo
from datetime import datetime, timedelta, timezone

import pandas as pd

sys.path.insert(0, "/research/crypto_updown")
from updown_common import (ASSET_ALIASES, HORIZON_S, MARKETS_PATH, RESULTS,  # noqa: E402
                           study_connect)

ET = zoneinfo.ZoneInfo("America/New_York")

MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"])}

SLUG_EPOCH = re.compile(r"^([a-z]+)-(?:updown|up-or-down)-(5m|15m|4h)-(\d{9,11})$")
SLUG_HOURLY = re.compile(r"^([a-z]+)-up-or-down-([a-z]+)-(\d{1,2})-(?:(\d{4})-)?(\d{1,2})-?(am|pm)-et(?:-candle|-\d+)?$")
SLUG_DAILY = re.compile(r"^([a-z]+)-up-or-down-on-([a-z]+)-(\d{1,2})(?:-(\d{4}))?(?:-\d+)?$")

# "<Month> <d>, <h>[:<mm>]<AM|PM>" — the first clock time in
# the question is the window start in every family
Q_TIME = re.compile(r"(January|February|March|April|May|June|July|August|September|October|November|December) "
                    r"(\d{1,2}),? \(?(\d{1,2})(?::(\d{2}))?\s?(AM|PM)")
Q_DATE = re.compile(r"on (January|February|March|April|May|June|July|August|September|October|November|December) "
                    r"(\d{1,2})\??")








############################################################
# et_epoch
############################################################
#
# ET wall-clock → epoch seconds, DST-aware (zoneinfo).
#
# Used by:
#   - parse_market (below)
############################################################

def et_epoch(year, month, day, hour, minute=0):
    return int(datetime(year, month, day, hour, minute, tzinfo=ET).timestamp())








############################################################
# year_for
############################################################
#
# Titles carry no year: take it from the scheduled end,
# stepping back one year for a December title whose end
# already falls in January (the New Year's Eve windows).
#
# Used by:
#   - parse_market (below)
############################################################

def year_for(month, end_epoch):
    end = datetime.fromtimestamp(end_epoch, timezone.utc)
    return end.year - 1 if (month == 12 and end.month == 1) else end.year








############################################################
# question_start
############################################################
#
# The window start printed in the question ("March 24,
# 8:45PM-8:50PM ET" → 20:45 ET), or None when the question
# carries no clock time.
#
# Used by:
#   - parse_market (below)
############################################################

def question_start(question, end_epoch):
    m = Q_TIME.search(question or "")
    if not m:
        return None
    month, day = MONTHS[m.group(1).lower()], int(m.group(2))
    hour, minute = int(m.group(3)) % 12, int(m.group(4) or 0)
    if m.group(5) == "PM":
        hour += 12
    return et_epoch(year_for(month, end_epoch), month, day, hour, minute)








############################################################
# parse_market
############################################################
#
# One markets_v row → (family, asset, horizon, start, end,
# title_ok) or None for non-crypto / unparseable slugs.
# title_ok says whether the window agrees with the time in
# the question (always True for daily, which has no clock
# time in the title).
#
# Used by:
#   - main (below)
############################################################

def parse_market(slug, question, end_epoch):
    m = SLUG_EPOCH.match(slug)
    if m and m.group(1) in ASSET_ALIASES:
        start = int(m.group(3))
        horizon = m.group(2)
        family = "updown" if "-updown-" in slug else "updown_old"
        return family, ASSET_ALIASES[m.group(1)], horizon, start, start + HORIZON_S[horizon], question_start(question, end_epoch) == start

    m = SLUG_HOURLY.match(slug)
    if m and m.group(1) in ASSET_ALIASES:
        start = question_start(question, end_epoch)
        if start is None:
            return None
        return "hourly", ASSET_ALIASES[m.group(1)], "1h", start, start + 3600, start + 3600 == end_epoch

    m = SLUG_DAILY.match(slug)
    if m and m.group(1) in ASSET_ALIASES:
        q = Q_DATE.search(question or "")
        if not q:
            return None
        month, day = MONTHS[q.group(1).lower()], int(q.group(2))
        year = int(m.group(4)) if m.group(4) else year_for(month, end_epoch)
        end = et_epoch(year, month, day, 12)
        start = int((datetime.fromtimestamp(end, ET) - timedelta(days=1)).timestamp())
        return "daily", ASSET_ALIASES[m.group(1)], "1d", start, end, True

    return None








############################################################
# main
############################################################
#
# Maps the universe, keeps markets whose outcome labels are
# exactly Up/Down, and writes the parquet + coverage table.
#
# Used by:
#   - run_all.sh (step 1)
############################################################

def main():
    con = study_connect()


    # STEP 1: every crypto_updown market with the fields the
    # study needs (timestamps as epoch — no pytz in image)
    # ======================================================
    raw = con.execute("""
        SELECT condition_id, market_id, event_id, slug, question, trim(answer1) AS answer1,
               trim(answer2) AS answer2, win1, resolved, gamma_volume,
               epoch(end_date)::BIGINT AS end_date_epoch, epoch(created_at)::BIGINT AS created_epoch
        FROM markets_v WHERE category = 'crypto_updown'
    """).df()
    print(f"crypto_updown markets: {len(raw):,}")


    # STEP 2: parse slug + question into (asset, window)
    # ==================================================
    parsed = [parse_market(s, q, e) for s, q, e in zip(raw.slug, raw.question, raw.end_date_epoch)]
    keep = [p is not None for p in parsed]
    m = raw[keep].copy()
    cols = ["family", "asset", "horizon", "start_epoch", "end_epoch", "title_ok"]
    m[cols] = pd.DataFrame([p for p in parsed if p is not None], index=m.index)
    m = m[(m.answer1 == "Up") & (m.answer2 == "Down")]
    m["horizon_s"] = m.horizon.map(HORIZON_S)
    m["month"] = pd.to_datetime(m.start_epoch, unit="s").dt.strftime("%Y-%m")
    print(f"mapped crypto markets with Up/Down labels: {len(m):,} "
          f"(dropped {len(raw) - len(m):,} non-crypto / unparseable / non-Up-Down)")
    bad = m[~m.title_ok]
    print(f"window disagrees with the question time: {len(bad):,}")
    print(bad[["slug", "question", "start_epoch", "end_date_epoch"]].head(20).to_string())


    # STEP 3: duplicates — two slugs for the same window
    # (e.g. "arch…" re-listings) are kept but flagged
    # ==================================================
    m["dup_window"] = m.duplicated(["asset", "horizon", "start_epoch"], keep=False)
    print(f"markets sharing a window with another market: {m.dup_window.sum():,}")


    # STEP 4: the integer market key mk — ordered by
    # (horizon, asset, start) so one horizon/asset series is
    # a contiguous mk range in the sorted fill files
    # ======================================================
    m = m.drop(columns=["answer1", "answer2"])
    m = m.sort_values(["horizon_s", "asset", "start_epoch", "condition_id"]).reset_index(drop=True)
    m.insert(0, "mk", range(len(m)))
    m["mk"] = m.mk.astype("int32")
    m.to_parquet(MARKETS_PATH, index=False)


    # STEP 5: coverage by family × asset × horizon × month
    # ====================================================
    cov = (m.groupby(["family", "horizon", "asset", "month"])
            .agg(n_markets=("condition_id", "size"), n_resolved=("resolved", "sum"),
                 title_ok=("title_ok", "mean"), gamma_volume_usd=("gamma_volume", "sum"))
            .reset_index())
    cov.to_csv(f"{RESULTS}/coverage_markets.csv", index=False)
    print(cov.groupby(["family", "horizon"]).agg(n=("n_markets", "sum"), res=("n_resolved", "sum"),
                                                 vol=("gamma_volume_usd", "sum")).to_string())
    print(m.groupby("asset").size().to_string())








if __name__ == "__main__":
    main()
