############################################################
#  [*] 09_lifecycle — cohorts, churn and concentration
#
#  Monthly new-wallet cohorts (month of the first fill):
#
#    lc_cohorts.csv        — size, archetype mix, retention
#                            at +1/+3/+6/+12 months, PnL
#    lc_retention.csv      — cohort × months-since-start
#                            share of wallets active
#    lc_cohort_pnl.csv     — cumulative resolved PnL by
#                            cohort and calendar month (PnL
#                            booked in the month the market
#                            stopped trading), updown apart
#    lc_archetype_pnl_quarter.csv — resolved PnL (and bp of
#                            volume) per archetype, group
#                            and booking quarter
#    lc_churn_*.csv        — do losers churn? retention past
#                            day 30 / day 90 by first-30-day
#                            PnL sign within activity strata,
#                            and a logit with controls
#    lc_archetype_month.csv — active wallets and volume per
#                            (month, archetype), updown apart
#    lc_concentration.csv  — per month: active wallets and
#                            the volume share of the top
#                            1% / 0.1% / 100 wallets, Gini;
#                            updown and other separately
#
#  First-30-day PnL is exact per fill: fills in the first 30
#  days, in markets that stopped trading within those 30
#  days (so the wallet saw the result), cash + win1 * tok1.
#
#    python3 /research/traders/09_lifecycle.py
############################################################


import numpy as np
import pandas as pd
from statsmodels.discrete.discrete_model import Logit

from traders_common import (
    study_connect, log, save, gini, MARKETS_PATH, WALLETS_PATH, WALLET_MONTH_PATH, ACTIVITY_PATH,
    ARCHETYPES_PATH, FIRST30_PATH, FIRST_S, TAPE_END, UPDOWN,
)








############################################################
# first30
############################################################
#
# Per wallet: fills, volume, updown volume and realized PnL
# in its first 30 days (PnL only from markets whose trading
# stopped inside the window — computed by
# 02_wallet_tables.py) plus its first and last fill (from
# the activity table).
#
# Used by:
#   - main (below)
############################################################

def first30():
    f30 = pd.read_parquet(FIRST30_PATH)
    act = pd.read_parquet(ACTIVITY_PATH, columns=["wid", "first_epoch", "last_epoch"])
    return f30.merge(act, on="wid")








############################################################
# cohort_pnl
############################################################
#
# Resolved PnL per (archetype, cohort, booking month, group)
# from the shared wallet_market cache (keyed by address /
# condition_id): a (wallet, market) PnL is booked in the
# month of the market's last fill. main rolls it up to the
# cohort tables and to archetype × quarter.
#
# Used by:
#   - main (below)
############################################################

def cohort_pnl(con):
    return con.execute(f"""
        SELECT a.archetype, strftime(to_timestamp(w.first_epoch), '%Y-%m') AS cohort,
               strftime(to_timestamp(m.last_fill), '%Y-%m') AS month,
               CASE WHEN m.category = '{UPDOWN}' THEN 'updown' ELSE 'other' END AS grp,
               sum(x.cash + m.win1 * x.tok1) AS pnl,
               sum(x.usd_vol) AS usd_vol,
               count(DISTINCT w.wid) AS wallets
        FROM wallet_market x
        JOIN read_parquet('{WALLETS_PATH}') w ON w.address = x.address
        JOIN read_parquet('{MARKETS_PATH}') m ON m.condition_id = x.condition_id
        JOIN read_parquet('{ARCHETYPES_PATH}') a ON a.wid = w.wid
        WHERE m.resolved
        GROUP BY ALL
        ORDER BY archetype, cohort, month, grp
    """).df()








############################################################
# concentration
############################################################
#
# Per month and group: active wallets, volume, the volume
# share of the top 1% / 0.1% of that month's wallets and of
# the top 100, and the Gini of wallet volume.
#
# Used by:
#   - main (below)
############################################################

def concentration(months):
    rows = []
    m = months.assign(usd_other=months.usd_vol - months.usd_updown)
    for grp, col in [("updown", "usd_updown"), ("other", "usd_other"), ("all", "usd_vol")]:
        for month, g in m[m[col] > 0].groupby("month"):
            v = np.sort(g[col].to_numpy())[::-1]
            tot = v.sum()
            k1, k01 = max(1, int(len(v) * 0.01)), max(1, int(len(v) * 0.001))
            rows.append({"month": month, "grp": grp, "wallets": len(v), "usd": tot,
                         "top1pct_share": v[:k1].sum() / tot, "top01pct_share": v[:k01].sum() / tot,
                         "top100_share": v[:100].sum() / tot, "gini": gini(v)})
    return pd.DataFrame(rows).sort_values(["grp", "month"])








############################################################
# churn_tables
############################################################
#
# Do losers churn? Among wallets whose first 30 days end
# before the tape end minus the follow-up window: retention
# (a fill after day 30 / after day 90) by the sign of the
# first-30-day PnL, within first-30-day activity strata and
# for updown-first vs other-first wallets; then a logit of
# retention on the PnL-sign dummies with activity, updown
# and cohort-month controls (cohort-clustered errors; HC1
# when there are too few cohorts to cluster on).
#
# Used by:
#   - main (below)
############################################################

def churn_tables(f30):
    d = f30[f30.first_epoch + FIRST_S + 90 * 86400 < TAPE_END].copy()
    d["ret30"] = d.last_epoch >= d.first_epoch + FIRST_S
    d["ret90"] = d.last_epoch >= d.first_epoch + FIRST_S + 60 * 86400
    d["pnl_sign"] = np.select([d.pnl30 > 1, d.pnl30 < -1], ["win", "loss"], "flat")
    d["act_b"] = pd.cut(d.n30, [0, 1, 5, 20, 100, 1e12], labels=["1", "2-5", "6-20", "21-100", "100+"])
    d["first_world"] = np.where(d.usd30_updown > 0.5 * d.usd30, "updown", "other")
    d["cohort"] = pd.to_datetime(d.first_epoch, unit="s").dt.strftime("%Y-%m")
    tab = (d.groupby(["first_world", "act_b", "pnl_sign"], observed=True)
             .agg(wallets=("wid", "size"), ret30=("ret30", "mean"), ret90=("ret90", "mean"),
                  mean_pnl30=("pnl30", "mean"))
             .reset_index())
    d["loss"] = (d.pnl_sign == "loss").astype(float)
    d["win"] = (d.pnl_sign == "win").astype(float)
    d["lusd"] = np.log10(d.usd30.clip(lower=1))
    d["ln30"] = np.log10(d.n30.clip(lower=1))
    d["upd"] = (d.first_world == "updown").astype(float)
    rows = []
    for y in ["ret30", "ret90"]:
        sub = d.sample(min(len(d), 1_500_000), random_state=1)
        x = pd.concat([sub[["loss", "win", "lusd", "ln30", "upd"]],
                       pd.get_dummies(sub.cohort, prefix="c", drop_first=True, dtype=float)], axis=1)
        x.insert(0, "const", 1.0)
        cov = ({"cov_type": "cluster", "cov_kwds": {"groups": pd.factorize(sub.cohort)[0]}}
               if sub.cohort.nunique() >= 10 else {"cov_type": "HC1"})
        fit = Logit(sub[y].astype(float), x).fit(disp=0, maxiter=200, **cov)
        for term in ["loss", "win", "lusd", "ln30", "upd"]:
            rows.append({"outcome": y, "term": term, "odds_ratio": np.exp(fit.params[term]),
                         "or_lo": np.exp(fit.conf_int().loc[term, 0]), "or_hi": np.exp(fit.conf_int().loc[term, 1]),
                         "n": int(fit.nobs)})
    return tab, pd.DataFrame(rows)








############################################################
# main
############################################################
#
# Cohort retention and PnL, churn, concentration.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()
    months = pd.read_parquet(WALLET_MONTH_PATH)
    wallets = pd.read_parquet(WALLETS_PATH, columns=["wid", "first_epoch"])
    wallets["cohort"] = pd.to_datetime(wallets.first_epoch, unit="s").dt.strftime("%Y-%m")
    arch = pd.read_parquet(ARCHETYPES_PATH, columns=["wid", "archetype"])


    # STEP 1: retention matrix and cohort summary
    # ===========================================
    mm = months[["wid", "month"]].merge(wallets[["wid", "cohort"]], on="wid")
    per = lambda s: pd.PeriodIndex(s, freq="M")  # noqa: E731
    mm["k"] = (per(mm.month) - per(mm.cohort)).map(lambda x: x.n)
    size = wallets.groupby("cohort").size().rename("wallets")
    ret = mm.groupby(["cohort", "k"]).wid.nunique().rename("active").reset_index().merge(size, on="cohort")
    ret["share_active"] = ret.active / ret.wallets
    save(ret, "lc_retention", echo=False)
    summ = size.reset_index()
    for k in [1, 3, 6, 12]:
        summ = summ.merge(ret[ret.k == k][["cohort", "share_active"]].rename(columns={"share_active": f"ret_m{k}"}),
                          on="cohort", how="left")
    mix = (wallets.merge(arch, on="wid").groupby(["cohort", "archetype"]).size().unstack(fill_value=0))
    mix = mix.div(mix.sum(axis=1), axis=0).add_prefix("share_").reset_index()
    save(summ.merge(mix, on="cohort", how="left"), "lc_cohorts")


    # STEP 2: cumulative PnL by cohort
    # ================================
    cpa = cohort_pnl(con)
    cp = cpa.groupby(["cohort", "month", "grp"], as_index=False)[["pnl", "usd_vol", "wallets"]].sum()
    cp["cum_pnl"] = cp.sort_values("month").groupby(["cohort", "grp"]).pnl.cumsum()
    save(cp, "lc_cohort_pnl", echo=False)
    tot = cp.groupby(["cohort", "grp"]).pnl.sum().unstack(fill_value=0).reset_index()
    save(tot.merge(size.reset_index(), on="cohort").assign(
        pnl_per_wallet_other=lambda x: x.other / x.wallets, pnl_per_wallet_updown=lambda x: x.updown / x.wallets),
         "lc_cohort_pnl_total")
    q = pd.PeriodIndex(cpa.month, freq="M").asfreq("Q").astype(str)
    aq = cpa.assign(quarter=q).groupby(["archetype", "grp", "quarter"], as_index=False)[["pnl", "usd_vol", "wallets"]].sum()
    save(aq.assign(bp=aq.pnl / aq.usd_vol * 1e4), "lc_archetype_pnl_quarter", echo=False)


    # STEP 3: do losers churn?
    # ========================
    f30 = first30()
    log(f"first-30-day table: {len(f30):,} wallets")
    tab, lr = churn_tables(f30)
    save(tab, "lc_churn_by_pnl_sign")
    save(lr, "lc_churn_logit")


    # STEP 4: concentration and archetype mix over time
    # =================================================
    save(concentration(months), "lc_concentration")
    mix_m = months.merge(arch, on="wid").assign(usd_other=lambda x: x.usd_vol - x.usd_updown)
    mix_m = mix_m.groupby(["month", "archetype"], as_index=False).agg(
        wallets=("wid", "size"), usd_updown=("usd_updown", "sum"), usd_other=("usd_other", "sum"))
    save(mix_m, "lc_archetype_month", echo=False)








if __name__ == "__main__":
    main()
