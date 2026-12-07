############################################################
#  [*] structure_v2/04_families — nested ladders from text
#
#  Q2 needs families of markets whose events are NESTED: if
#  the strict market resolves Yes, the loose one must too,
#  so p(strict) <= p(loose) at every instant. The families
#  are parsed from the question text of every traded,
#  non-neg-risk, non-up/down market (neg-risk sets are
#  mutually exclusive, not nested — that is Q1):
#
#    date    — "X by <date>?"  later deadline = looser
#    path_up — "reach / hit (HIGH) $K <period>"  higher K =
#              stricter (a "reach" family only when the same
#              asset and period lists "dip to" strikes too —
#              old events used "reach" below the spot);
#              path_dn — "dip to / hit (LOW) $K"  lower K =
#              stricter
#    strike  — "above K on <time>"  higher K = stricter
#              (strike_dn: "below K"  lower K = stricter)
#    ou      — "<game>: O/U L" (token1 = Over)  higher L =
#              stricter
#    plus    — "<player>: N+ <stat>"  higher N = stricter
#    spread  — "Spread: <team> (-L)" (token1 = the team)
#              higher L = stricter
#
#  Each market gets x (the deadline epoch, strike, line or
#  N) and the stem (the question with x replaced by '#').
#  x is oriented so that a LARGER `rank` is always STRICTER
#  (rank = -x for date and path_dn / strike_dn).
#
#  Family identity: markets with the same (type, stem) are
#  one family only if they belong to the same underlying
#  occasion —
#    date / path / strike — overlapping trading lifetimes
#        [t0, end] (a chain of overlaps; a rolling series
#        listed after the previous one ended is a new
#        family), plus the t0 year for path / strike stems
#        that name a period without a year
#    ou / plus / spread — the catalog event when known, else
#        markets resolving within 6 h of each other (the
#        V2-era chain-only markets carry no event; the
#        game's identity a trader sees in the listing is
#        recovered from the resolution time — never from
#        the outcome)
#  Questions with a time of day, ranges ("between"), or
#  "or more / or lower" qualifiers are skipped.
#
#  Validation (ex post, the parser's quality bar): among
#  nested pairs with both markets resolved, a pair with the
#  strict market Yes and the loose one No is impossible
#  unless the parse is wrong — its rate per type is
#  reported; types failing it are not used downstream.
#
#  Outputs: cache/families.parquet (mkt, ftype, fam, x,
#  rank, stem, t0); results/families_summary.csv,
#  families_validation.csv, families_examples.csv.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/structure_v2/04_families.py
############################################################


import calendar
import datetime as dt
import os
import re

import numpy as np
import pandas as pd

from structure_lib import CACHE, FAMILIES_PATH, MARKETS_PATH, log, open_con, save

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
MONTHS["sept"] = 9
MON_RE = "|".join(sorted(MONTHS, key=len, reverse=True))

# a number with thousands separators / decimals and an
# optional magnitude suffix ($3.0T, 450.0k, 119m, 4.25%)
NUM = r"\$?(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s?(?P<unit>k|m|b|bn|t|%)?(?![\w.])"
UNIT = {None: 1, "k": 1e3, "m": 1e6, "b": 1e9, "bn": 1e9, "t": 1e12, "%": 1}

DATE_RE = re.compile(
    rf"\b(?P<kw>by|before)\s+(?:the\s+)?(?P<eo>end\s+of\s+)?(?P<mon>{MON_RE})\.?"
    rf"(?:\s+(?P<day>\d{{1,2}})(?:st|nd|rd|th)?)?(?:,?\s+(?P<year>20\d\d))?(?![\w-])"
)
YEAR_RE = re.compile(r"\b(?P<kw>by|before)\s+(?:the\s+)?(?P<eo>end\s+of\s+)?(?P<year>20\d\d)(?![\w-])")
PATH_UP_RE = re.compile(rf"\b(?:reach|hit \(high\)|climb to|rise to|surpass)\s+{NUM}")
PATH_DN_RE = re.compile(rf"\b(?:dip to|hit \(low\)|fall to|drop to|dip below|fall below|drop below)\s+{NUM}")
STRIKE_UP_RE = re.compile(rf"\b(?:above|greater than|more than|higher than)\s+{NUM}")
STRIKE_DN_RE = re.compile(rf"\b(?:below|less than|lower than|fewer than)\s+{NUM}")
OU_RE = re.compile(r"(?:o/u|over/under)\s*(?P<num>\d+(?:\.\d+)?)(?![\d.])")
PLUS_RE = re.compile(r"^(?P<name>[^:?]{3,60}): (?P<num>\d+)\+ (?P<stat>[a-z][a-z +]*)$")
SPREAD_RE = re.compile(r"^(?P<pre>(?:[0-9a-z]{1,4} )?spread): (?P<team>.+?) \((?P<sign>-)(?P<num>\d+(?:\.\d+)?)\)$")

# a question naming a range or an open-ended qualifier is
# not a clean ladder member; a date ladder naming a time of
# day ("by 6:30PM on June 19") is skipped too (strike
# ladders keep theirs — every strike shares the stem's time)
SKIP_RE = re.compile(r"(\bbetween\b|\bor (more|less|lower|higher|above|below|fewer)\b|\brange\b)")
TIME_RE = re.compile(r"\d(:\d\d)?\s?(am|pm)\b")

# sports-line families without a catalog event: markets of
# one game resolve within this many seconds of each other;
# a stem naming no team or player ("map 1 total rounds:
# over/under #") cannot tell two games apart, so such
# families need the catalog event
GAME_RESOLVE_GAP = 6 * 3600
GENERIC_RE = re.compile(r"^(map \d|game \d|games? total|total |set \d|match |series|1st|2nd|first|round|both teams|team total)")

# date / path ladders count from the market's listing ("…
# by June 30" asks about the window from its creation): a
# pair is nested only if both were listed within this many
# seconds of each other (pair-level rule, applied in
# validate and downstream)
LISTED_TOGETHER = 7 * 86400
WINDOWED = ["date", "path_up", "path_dn"]








############################################################
# deadline_epoch
############################################################
#
# The UTC epoch of a parsed "by / before <date>" phrase, or
# None when the phrase is ambiguous ("by June" without a
# day and without "end of"; "by 2027"). "before <month>" is
# the start of that month, "before <year>" Jan 1 of it, "end
# of <month>" its last day. A missing year is the first
# occurrence on or after the anchor `a`: the chain
# resolution time - 7 days when the market has resolved (a
# No resolves just after its deadline, an early Yes before
# it), else the first fill - 1 day (a market is listed
# before its deadline). The rules text a trader reads names
# the year; the resolution time only recovers it — anchoring
# on the first fill alone misread "by December 31?" listed
# in late December as the same year. Deadlines are end of
# day (23:59:59 UTC; ET is 4–5 h later — irrelevant for
# ordering distinct days).
#
# Used by:
#   - parse_one (below)
############################################################

def deadline_epoch(m, a, year_only=False):
    t0d = dt.datetime.fromtimestamp(a, dt.timezone.utc)
    kw, eo = m.group("kw"), m.group("eo")
    if year_only:
        y = int(m.group("year"))
        if kw == "before":
            return dt.datetime(y, 1, 1, tzinfo=dt.timezone.utc).timestamp() - 1
        return dt.datetime(y, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc).timestamp() if eo else None
    mon, day, year = MONTHS[m.group("mon")], m.group("day"), m.group("year")
    if day is None and not eo and kw != "before":
        return None
    y = int(year) if year else t0d.year
    for _ in range(2):
        if kw == "before" and day is None:
            d = dt.datetime(y, mon, 1, tzinfo=dt.timezone.utc) - dt.timedelta(seconds=1)
        elif day is None or eo:
            d = dt.datetime(y, mon, calendar.monthrange(y, mon)[1], 23, 59, 59, tzinfo=dt.timezone.utc)
        else:
            dd = int(day)
            if dd < 1 or dd > calendar.monthrange(y, mon)[1]:
                return None
            d = dt.datetime(y, mon, dd, 23, 59, 59, tzinfo=dt.timezone.utc)
            if kw == "before":
                d -= dt.timedelta(days=1)
        if year or d >= t0d:
            return d.timestamp()
        y += 1
    return None








############################################################
# number_of
############################################################
#
# The value of a NUM match: thousands separators dropped,
# magnitude suffix applied.
#
# Used by:
#   - parse_one (below)
############################################################

def number_of(m):
    return float(m.group("num").replace(",", "")) * UNIT[m.group("unit") if "unit" in m.groupdict() else None]








############################################################
# parse_one
############################################################
#
# One lower-cased question → (ftype, stem, x, rank) or None;
# `a` is the year-inference anchor of deadline_epoch.
# Types are tried in a fixed order and the FIRST that
# matches wins; a question matching two different ladder
# patterns (a dated strike "reach $K by June 30") is taken
# by its number (path / strike) — its date ladder sibling
# would need the same strike, which the stem keeps.
#
# Used by:
#   - parse_all (below)
############################################################

def parse_one(q, a):
    if SKIP_RE.search(q):
        return None
    for ftype, rx, sign in (("path_up", PATH_UP_RE, 1), ("path_dn", PATH_DN_RE, -1),
                            ("strike_up", STRIKE_UP_RE, 1), ("strike_dn", STRIKE_DN_RE, -1)):
        m = rx.search(q)
        if m and "o/u" not in q and "over/under" not in q:
            x = number_of(m)
            return ftype, q[:m.start("num")] + "#" + q[m.end():], x, sign * x
    m = OU_RE.search(q)
    if m:
        x = float(m.group("num"))
        return "ou", q[:m.start("num")] + "#" + q[m.end("num"):], x, x
    m = PLUS_RE.match(q)
    if m:
        x = float(m.group("num"))
        return "plus", f"{m.group('name')}: #+ {m.group('stat')}", x, x
    m = SPREAD_RE.match(q)
    if m:
        x = float(m.group("num"))
        return "spread", f"{m.group('pre')}: {m.group('team')} (-#)", x, x
    for rx, year_only in ((DATE_RE, False), (YEAR_RE, True)):
        m = rx.search(q)
        if m and q.rstrip().endswith("?") and not TIME_RE.search(q):
            x = deadline_epoch(m, a, year_only)
            if x is None:
                return None
            return "date", q[:m.start()] + f"{m.group('kw')} <date>" + q[m.end():], x, -x
    return None








############################################################
# parse_all
############################################################
#
# Runs parse_one over the candidate markets and drops
# within-stem duplicates of x (two listings of the same
# line / deadline are not a ladder step).
#
# Used by:
#   - main (below)
############################################################

def parse_all(mk):
    rows = []
    anchor = np.where(mk.resolved_epoch.notna(), mk.resolved_epoch.fillna(0) - 7 * 86400, mk.t0 - 86400)
    for mkt, q, a in zip(mk.mkt.to_numpy(), mk.question.to_numpy(), anchor):
        r = parse_one(" ".join(str(q).lower().split()), int(a))
        if r:
            rows.append((mkt, *r))
    p = pd.DataFrame(rows, columns=["mkt", "ftype", "stem", "x", "rank"])
    return p.merge(mk, on="mkt")








############################################################
# assign_families
############################################################
#
# The family id of every parsed market (see header):
# lifetime-overlap chains for date / path / strike stems,
# catalog event else resolution-time clusters for sports
# lines. Families with fewer than two distinct x are
# dropped.
#
# Used by:
#   - main (below)
############################################################

def assign_families(p):
    p = p.copy()
    p["t_end"] = p.resolved_epoch.fillna(p.t_last).astype(float)
    p["year0"] = pd.to_datetime(p.t0, unit="s").dt.year
    out = []


    # STEP 1: date / path / strike — overlapping lifetimes
    # ====================================================
    a = p[p.ftype.isin(["date", "path_up", "path_dn", "strike_up", "strike_dn"])].copy()
    a["key"] = a.ftype + "|" + a.stem + np.where(a.ftype == "date", "", "|" + a.year0.astype(str))
    a = a.sort_values(["key", "t0"])
    run_end = a.groupby("key").t_end.cummax().shift(1)
    new = (a.key != a.key.shift(1)) | (a.t0 > run_end)
    a["fam"] = "L" + new.cumsum().astype(str)
    out.append(a)


    # STEP 2: sports lines — event, else resolution clusters
    # ======================================================
    b = p[p.ftype.isin(["ou", "plus", "spread"])].copy()
    has_ev = b.event_id.notna()
    be = b[has_ev].assign(fam=lambda d: "E" + d.ftype + "|" + d.event_id.astype(str) + "|" + d.stem)
    bc = b[~has_ev & b.resolved_epoch.notna() & ~b.stem.str.match(GENERIC_RE)].copy()
    bc["key"] = bc.ftype + "|" + bc.stem
    bc = bc.sort_values(["key", "resolved_epoch"])
    gap = bc.resolved_epoch.diff()
    new = (bc.key != bc.key.shift(1)) | (gap > GAME_RESOLVE_GAP)
    bc["fam"] = "R" + new.cumsum().astype(str)
    out += [be, bc]


    # STEP 2.1: "reach $K" is ambiguous — Polymarket's older
    # price events used "reach" for strikes BELOW the spot too
    # (a dip, so not nested with the strikes above it; e.g.
    # "Will Bitcoin reach $85,000 in December?" listed at
    # $96k in Dec 2024). A reach family is kept only if the
    # same asset and period also lists "dip to" strikes, i.e.
    # its reach strikes are the up side of the event
    reach = a[(a.ftype == "path_up") & a.stem.str.contains(r"\breach\b", regex=True)]
    dips = set((a[a.ftype == "path_dn"].stem.str.replace(r"\bdip to\b", "reach", regex=True) + "|"
                + a[a.ftype == "path_dn"].year0.astype(str)))
    orphan = ~(reach.stem + "|" + reach.year0.astype(str)).isin(dips)
    out[0] = a.drop(index=reach.index[orphan.to_numpy()])


    # STEP 3: keep families with >= 2 distinct x
    # ==========================================
    f = pd.concat(out, ignore_index=True)
    f = f.drop_duplicates(["fam", "x"], keep=False)
    nx = f.groupby("fam").x.transform("nunique")
    return f[nx >= 2].reset_index(drop=True)








############################################################
# pair_ok
############################################################
#
# The pair-level nesting rule on a frame of pairs (columns
# ftype, t0_s, t0_l): date and path pairs must have been
# listed together (LISTED_TOGETHER), other types always
# pass.
#
# Used by:
#   - validate (below)
#   - 08_ladders.py (the same rule, inlined: family_pairs)
############################################################

def pair_ok(pr):
    windowed = pr.ftype.isin(WINDOWED)
    return ~windowed | ((pr.t0_s - pr.t0_l).abs() <= LISTED_TOGETHER)








############################################################
# validate
############################################################
#
# Every within-family pair (strict = larger rank) passing
# pair_ok with both markets resolved: the impossible outcome
# (strict Yes, loose No) per type, plus family counts.
#
# Used by:
#   - main (below)
############################################################

def validate(f):
    r = f[f.win1.notna()][["fam", "ftype", "mkt", "rank", "win1", "t0"]]
    pr = r.merge(r, on=["fam", "ftype"], suffixes=("_s", "_l"))
    pr = pr[(pr.rank_s > pr.rank_l) & pair_ok(pr)]
    pr["bad"] = (pr.win1_s == 1) & (pr.win1_l == 0)
    v = pr.groupby("ftype").agg(pairs=("bad", "size"), bad=("bad", "sum"), fams=("fam", "nunique")).reset_index()
    v["bad_rate"] = v.bad / v.pairs
    fam_bad = pr.groupby(["ftype", "fam"]).bad.any().reset_index()
    v = v.merge(fam_bad.groupby("ftype").bad.mean().rename("fam_bad_rate").reset_index(), on="ftype")
    return v, pr








############################################################
# main
############################################################
#
# Candidates → parse → families → validation tables, then
# cache/families.parquet with the validation flag per type.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()
    mk = con.execute(f"""
        SELECT mkt, question, event_id, category, src, win1, resolved_epoch, end_epoch,
               coalesce(t0_prod, created_epoch)::BIGINT AS t0, coalesce(tl_prod, t0_prod, created_epoch)::BIGINT AS t_last,
               maker_volume_usd AS usd
        FROM read_parquet('{MARKETS_PATH}')
        WHERE NOT ud AND NOT neg_risk AND coalesce(maker_fills, 0) > 0 AND question IS NOT NULL
    """).df()
    log(f"{len(mk):,} candidate markets")
    p = parse_all(mk)
    log(f"{len(p):,} parsed")
    f = assign_families(p)
    log(f"{len(f):,} markets in {f.fam.nunique():,} families")

    v, pr = validate(f)
    save(v, "families_validation")
    summ = f.groupby("ftype").agg(markets=("mkt", "size"), families=("fam", "nunique"),
                                  usd_m=("usd", lambda s: s.sum() / 1e6)).reset_index()
    save(summ, "families_summary")
    bad = pr[pr.bad].merge(f[["mkt", "question"]].rename(columns={"mkt": "mkt_s", "question": "q_strict"}), on="mkt_s")
    bad = bad.merge(f[["mkt", "question"]].rename(columns={"mkt": "mkt_l", "question": "q_loose"}), on="mkt_l")
    ex = f.sort_values("usd", ascending=False).groupby("ftype").head(12)[["ftype", "fam", "question", "x", "rank", "win1", "usd"]]
    save(pd.concat([ex.assign(kind="top"), bad.groupby("ftype").head(15)[["ftype", "fam", "q_strict", "q_loose"]].assign(kind="bad")]),
         "families_examples", max_rows=150)
    f[["mkt", "ftype", "fam", "x", "rank", "stem", "t0"]].to_parquet(f"{FAMILIES_PATH}.part", index=False)
    os.replace(f"{FAMILIES_PATH}.part", FAMILIES_PATH)








if __name__ == "__main__":
    main()
