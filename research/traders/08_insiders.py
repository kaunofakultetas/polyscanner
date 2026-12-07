############################################################
#  [*] 08_insiders — insider-like / anomalous betting
#
#  Do fresh wallets that open with a big bet on a longshot
#  win more often than the price says? The unit is an ENTRY
#  EPISODE (extracted by 02_wallet_tables.py): all BUY fills
#  of one wallet in one outcome token of one market within
#  24h of its first buy of that token.
#
#    q        — the episode's VWAP price of the bought token
#               (what the bettor paid = implied probability)
#    stake    — dollars spent in the 24h, tokens — bought
#    age      — seconds from the wallet's first fill anywhere
#               to the episode start; prior = markets the
#               wallet had entered before this one
#    t_sig<X> — first moment the running stake reached $X
#               (1k, 5k): when a live monitor could act;
#               q_sig<X> = the VWAP paid up to then
#    q_copy<X>— the token's market price 5 minutes after
#               t_sig<X> (05's forward prices): what a copier
#               pays — NULL if the market stopped trading
#    won      — the bought token won (resolved markets)
#
#  Descriptive tables compare the win rate with mean q (a
#  bet at q wins ~q of the time without information; less
#  for longshots — favorite-longshot bias) and report the
#  copy return per $ at q_copy1k + cost, clustered by event.
#  New-wallet clusters: cluster_prior = other fresh wallets
#  that opened a longshot episode on the SAME token in the
#  24h before this one started (no lookahead).
#
#  The score is evaluated at t_sig1k with ex-ante features
#  only, against the copy price: designed on episodes that
#  started before DESIGN_END, checked on DESIGN_END → SPLIT
#  and evaluated ONCE on SPLIT → cutover.
#
#    results/ins_*.csv
#
#    python3 /research/traders/08_insiders.py
############################################################


import numpy as np
import pandas as pd
from statsmodels.genmod import families
from statsmodels.genmod.generalized_linear_model import GLM

from traders_common import (
    study_connect, log, save, cluster_bootstrap, CACHE, MARKETS_PATH, WALLETS_PATH, EPISODES_DIR, EPISODE_S,
    SIGNALS, DESIGN_END, SPLIT_EPOCH, TAPE_END, UPDOWN,
)

FWD_DIR = f"{CACHE}/fwd"

# a wallet is FRESH at an episode when it is at most this
# old and has entered at most FRESH_PRIOR markets before
FRESH_AGE_S = 7 * 86400
FRESH_PRIOR = 2

# longshot threshold on q, and the widest q the score sees
LONGSHOT_Q = 0.2
SCORE_MAX_Q = 0.35

# updown episodes are kept for markets with
# hash(mid) % UPDOWN_SAMPLE_MOD = 0 only (they are a side
# show here and would not fit the memory budget in full)
UPDOWN_SAMPLE_MOD = 10

# copy-trade cost sensitivity (price points added to entry)
COSTS = [0.0, 0.01, 0.02]

# months covered by each period (per-month base rates)
MONTHS = {"design": (DESIGN_END - 1668988800) / (30.44 * 86400),
          "validation": (SPLIT_EPOCH - DESIGN_END) / (30.44 * 86400),
          "test": (TAPE_END - SPLIT_EPOCH) / (30.44 * 86400)}

AGE_EDGES = [-1, 3600, 86400, 7 * 86400, 30 * 86400, 1e12]
AGE_LABELS = ["<1h", "1h-1d", "1-7d", "7-30d", ">30d"]
STAKE_EDGES = [0, 500, 2000, 10000, 1e12]
STAKE_LABELS = ["50-500", "500-2k", "2k-10k", "10k+"]
Q_EDGES = [0, 0.05, 0.1, 0.2, 0.35, 0.5]
Q_LABELS = ["<5c", "5-10c", "10-20c", "20-35c", "35-50c"]








############################################################
# load_episodes
############################################################
#
# All episodes (updown on a market sample) with market
# facts, outcome, the ex-ante hours to the scheduled end at
# t0 and at t_sig1k, buckets, cluster_prior and the copy
# prices. `period` is design / validation / test by episode
# start.
#
# Used by:
#   - main (below)
############################################################

def load_episodes(con):
    copies = ",\n".join(
        f"""CASE WHEN f{x}.f_5m IS NULL OR e.t_sig{x}k + 300 >= m.last_fill THEN NULL
                 WHEN e.d = 1 THEN f{x}.f_5m ELSE 1 - f{x}.f_5m END AS q_copy{x}k"""
        for x in [s // 1000 for s in SIGNALS])
    joins = "\n".join(
        f"LEFT JOIN read_parquet('{FWD_DIR}/*.parquet') f{x} ON f{x}.mid = e.mid AND f{x}.minute = e.t_sig{x}k // 60"
        for x in [s // 1000 for s in SIGNALS])
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE ep AS
        SELECT e.*, m.eid, m.category, m.neg_risk, m.resolved,
               CASE WHEN m.category = '{UPDOWN}' THEN 'updown' ELSE 'other' END AS grp,
               CASE WHEN m.resolved THEN (e.d = 1 AND m.win1 = 1) OR (e.d = -1 AND m.win1 = 0) END AS won,
               (m.end_epoch - e.t0) / 3600.0 AS h_to_end,
               (m.end_epoch - e.t_sig1k) / 3600.0 AS h_to_end_sig,
               {copies},
               CASE WHEN e.t0 < {DESIGN_END} THEN 'design' WHEN e.t0 < {SPLIT_EPOCH} THEN 'validation' ELSE 'test' END AS period
        FROM read_parquet('{EPISODES_DIR}/episodes_*.parquet') e
        JOIN read_parquet('{MARKETS_PATH}') m USING (mid)
        {joins}
        WHERE m.category <> '{UPDOWN}' OR hash(e.mid) % {UPDOWN_SAMPLE_MOD} = 0
    """)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE fresh AS
        SELECT wid, mid, d, t0 FROM ep
        WHERE age <= {FRESH_AGE_S} AND prior <= {FRESH_PRIOR} AND q <= {LONGSHOT_Q} AND grp = 'other'
    """)
    df = con.execute(f"""
        SELECT ep.*, coalesce(c.cluster_prior, 0) AS cluster_prior
        FROM ep
        LEFT JOIN (
            SELECT e.wid, e.mid, e.d, count(DISTINCT x.wid) AS cluster_prior
            FROM ep e
            JOIN fresh x ON x.mid = e.mid AND x.d = e.d AND x.wid <> e.wid
                        AND x.t0 < e.t0 AND x.t0 >= e.t0 - {EPISODE_S}
            WHERE e.grp = 'other' AND e.q <= {SCORE_MAX_Q}
            GROUP BY e.wid, e.mid, e.d
        ) c USING (wid, mid, d)
    """).df()
    df["fresh"] = (df.age <= FRESH_AGE_S) & (df.prior <= FRESH_PRIOR)
    df["age_b"] = pd.cut(df.age, AGE_EDGES, labels=AGE_LABELS)
    df["stake_b"] = pd.cut(df.stake, STAKE_EDGES, labels=STAKE_LABELS, right=False)
    df["q_b"] = pd.cut(df.q, Q_EDGES, labels=Q_LABELS, right=True)
    df["prior_b"] = pd.cut(df.prior, [-1, 0, 2, 9, 1e9], labels=["0", "1-2", "3-9", "10+"])
    return df








############################################################
# outcome_row
############################################################
#
# One summary row for a set of resolved episodes: counts,
# mean q vs win rate (event-bootstrap CI), their ratio, the
# bettors' own return (tokens paid 1 when won, over stake),
# and the copy return per $ at each cost (buy at
# q_copy<sig> + cost, paid 1 when won; event bootstrap).
#
# Used by:
#   - outcome_table, main (below)
############################################################

def outcome_row(g, sig="1k"):
    g = g[g.resolved.fillna(False).astype(bool)]
    row = {"episodes": len(g), "wallets": g.wid.nunique(), "events": g.eid.nunique(),
           "stake": g.stake.sum(), "mean_q": g.q.mean()}
    if len(g) == 0:
        return row
    won = g.won.astype(float)
    pt, lo, hi = cluster_bootstrap(won, np.ones(len(g)), g.eid, n_boot=300)
    row.update({"win_rate": pt, "win_lo": lo, "win_hi": hi, "win_over_q": pt / g.q.mean(),
                "own_ret": (g.tokens * won - g.stake).sum() / g.stake.sum()})
    c = g[g[f"q_copy{sig}"].notna() & (g[f"q_copy{sig}"] > 0) & (g[f"q_copy{sig}"] < 1)]
    row["copy_n"] = len(c)
    row["copy_mean_q"] = c[f"q_copy{sig}"].mean() if len(c) else np.nan
    for cost in COSTS:
        if len(c) < 2:
            continue
        px = (c[f"q_copy{sig}"] + cost).clip(upper=0.999)
        pt, lo, hi = cluster_bootstrap(c.won.astype(float) / px - 1, np.ones(len(c)), c.eid, n_boot=300)
        row.update({f"copy_ret_c{int(cost * 100)}": pt, f"copy_lo_c{int(cost * 100)}": lo,
                    f"copy_hi_c{int(cost * 100)}": hi})
    return row








############################################################
# outcome_table
############################################################
#
# outcome_row per combination of the given columns.
#
# Used by:
#   - main (below)
############################################################

def outcome_table(df, by, sig="1k"):
    rows = []
    for key, g in df.groupby(by, observed=True):
        key = key if isinstance(key, tuple) else (key,)
        rows.append({**dict(zip(by, key)), **outcome_row(g, sig)})
    return pd.DataFrame(rows)








############################################################
# score_frame
############################################################
#
# The episodes the score applies to: non-updown, resolved,
# stake reached $1k within 24h (t_sig1k set), paid at most
# SCORE_MAX_Q up to then, copy price known. Everything in
# the design matrix is known at t_sig1k: freshness at t0,
# the VWAP paid so far, earlier fresh wallets on the same
# token, hours to the SCHEDULED end, market type.
#
# Used by:
#   - fit_score, score_eval (below)
############################################################

def score_frame(df):
    s = df[(df.grp == "other") & df.resolved.fillna(False).astype(bool) & df.t_sig1k.notna()
           & (df.q_sig1k <= SCORE_MAX_Q) & df.q_copy1k.notna() & (df.q_copy1k > 0) & (df.q_copy1k < 1)].copy()
    x = pd.DataFrame(index=s.index)
    x["const"] = 1.0
    x["fresh"] = s.fresh.astype(float)
    x["age_lt1d"] = (s.age < 86400).astype(float)
    x["prior0"] = (s.prior == 0).astype(float)
    x["q_paid_lt10"] = (s.q_sig1k < 0.1).astype(float)
    x["cluster1"] = (s.cluster_prior >= 1).astype(float)
    x["cluster3"] = (s.cluster_prior >= 3).astype(float)
    x["negrisk"] = s.neg_risk.astype(float)
    x["end_lt24h"] = (s.h_to_end_sig < 24).astype(float)
    for c in ["politics", "sports", "crypto_other", "culture", "economics", "weather"]:
        x[f"cat_{c}"] = (s.category == c).astype(float)
    qc = s.q_copy1k.clip(0.005, 0.995)
    return s, x, np.log(qc / (1 - qc))








############################################################
# fit_score
############################################################
#
# The insider score: a logistic model of `won` with the
# copy price's log-odds as an OFFSET, so each coefficient is
# excess information beyond what a copier pays. Fitted on
# design-period episodes, event-clustered errors.
#
# Used by:
#   - main (below)
############################################################

def fit_score(df):
    s, x, off = score_frame(df)
    tr = (s.period == "design").to_numpy()
    # a term that never varies in the design period (no such
    # category, no big clusters yet) cannot be estimated
    keep = [c for c in x.columns if c == "const" or x.loc[tr, c].nunique() > 1]
    fit = GLM(s.won[tr].astype(float), x.loc[tr, keep], family=families.Binomial(), offset=off[tr]).fit(
        cov_type="cluster", cov_kwds={"groups": s.eid[tr].to_numpy()})
    return fit








############################################################
# score_eval
############################################################
#
# Applies the fitted score in every period: mean
# log-likelihood gain over the price-only benchmark, and per
# score quintile the realized win rate vs the mean copy
# price, the copy return and the base rate (episodes per
# month).
#
# Used by:
#   - main (below)
############################################################

def score_eval(df, fit):
    s, x, off = score_frame(df)
    eta = x.to_numpy() @ fit.params.reindex(x.columns).fillna(0).to_numpy() + off.to_numpy()
    s = s.assign(p=1 / (1 + np.exp(-eta)), p0=1 / (1 + np.exp(-off)), excess=eta - off.to_numpy())
    rows = []
    for period, g in s.groupby("period"):
        y = g.won.astype(float)
        ll = (y * np.log(g.p) + (1 - y) * np.log(1 - g.p)).mean()
        ll0 = (y * np.log(g.p0) + (1 - y) * np.log(1 - g.p0)).mean()
        g = g.assign(quintile=pd.qcut(g.excess.rank(method="first"), 5, labels=False))
        for qn, h in g.groupby("quintile"):
            rows.append({"period": period, "quintile": int(qn), "ll_gain_per_ep": ll - ll0,
                         "mean_pred": h.p.mean(), "per_month": len(h) / MONTHS[period], **outcome_row(h)})
    return pd.DataFrame(rows)








############################################################
# main
############################################################
#
# Episodes → descriptive tables → clusters →
# score design and the one-shot test → the simple rules.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()


    # STEP 1: the episodes of 02 with market facts
    # ============================================
    df = load_episodes(con)
    log(f"episodes: {len(df):,} (resolved {int(df.resolved.sum()):,}); fresh longshots: "
        f"{int((df.fresh & (df.q <= LONGSHOT_Q) & (df.grp == 'other')).sum()):,}")


    # STEP 2: how often do longshot bets win vs the price?
    # ====================================================
    ls = df[df.q <= LONGSHOT_Q]
    save(outcome_table(ls, ["grp", "fresh", "stake_b"]), "ins_longshot_fresh_stake")
    save(outcome_table(ls[ls.grp == "other"], ["age_b", "prior_b"]), "ins_longshot_age_prior")
    save(outcome_table(df[df.grp == "other"], ["q_b", "fresh"]), "ins_q_fresh")
    big = ls[(ls.grp == "other") & ls.fresh & (ls.stake >= 2000)]
    save(outcome_table(big, ["category"]), "ins_fresh_big_by_category")
    save(outcome_table(big.assign(neg_risk=big.neg_risk.astype(bool)), ["neg_risk"]), "ins_fresh_big_by_negrisk")
    save(outcome_table(big.assign(h_b=pd.cut(big.h_to_end, [-1e9, 1, 24, 24 * 7, 1e12],
                                              labels=["<1h", "1-24h", "1-7d", ">7d"])), ["h_b"]),
         "ins_fresh_big_by_time_to_end")


    # STEP 3: new-wallet clusters on the same token
    # =============================================
    fl = ls[(ls.grp == "other") & ls.fresh]
    fl = fl.assign(cluster_b=pd.cut(fl.cluster_prior, [-1, 0, 1, 3, 1e9], labels=["0", "1", "2-3", "4+"]))
    save(outcome_table(fl, ["cluster_b"]), "ins_cluster")


    # STEP 4: the score — design, validation, one-shot test
    # =====================================================
    fit = fit_score(df)
    coef = pd.DataFrame({"coef": fit.params, "se": fit.bse, "z": fit.tvalues, "p": fit.pvalues})
    save(coef.reset_index().rename(columns={"index": "term"}), "ins_score_coefficients")
    save(score_eval(df, fit), "ins_score_eval")


    # STEP 5: the simple production rules and their base rates
    # ========================================================
    rows = []
    for sig in ["1k", "5k"]:
        rule = df[(df.grp == "other") & df.fresh & df[f"t_sig{sig}"].notna() & (df[f"q_sig{sig}"] <= LONGSHOT_Q)]
        for period, g in rule.groupby("period"):
            rows.append({"rule": f"fresh & paid<=20c & stake>=${sig}", "period": period,
                         "flags_per_month": len(g) / MONTHS[period], **outcome_row(g, sig)})
        base = df[(df.grp == "other") & ~df.fresh & df[f"t_sig{sig}"].notna() & (df[f"q_sig{sig}"] <= LONGSHOT_Q)]
        for period, g in base.groupby("period"):
            rows.append({"rule": f"NOT fresh & paid<=20c & stake>=${sig} (baseline)", "period": period,
                         "flags_per_month": len(g) / MONTHS[period], **outcome_row(g, sig)})
    save(pd.DataFrame(rows), "ins_rule_by_period")
    rule = df[(df.grp == "other") & df.fresh & df.t_sig1k.notna() & (df.q_sig1k <= LONGSHOT_Q)]
    top = rule[rule.resolved.fillna(False).astype(bool) & rule.won.fillna(False).astype(bool)].nlargest(200, "stake")
    wallets = pd.read_parquet(WALLETS_PATH, columns=["wid", "address"])
    markets = pd.read_parquet(MARKETS_PATH, columns=["mid", "question"])
    save(top.merge(wallets, on="wid").merge(markets, on="mid")[
        ["address", "question", "category", "period", "q", "q_sig1k", "q_copy1k", "stake", "tokens", "age", "prior",
         "cluster_prior", "h_to_end"]], "ins_top_fresh_longshot_wins", echo=False)








if __name__ == "__main__":
    main()
