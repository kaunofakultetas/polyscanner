############################################################
#  [*] signals/05_models — can wallet flow beat the price?
#
#  Per decision family (T = the brief's t_last-anchors,
#  descriptive; R = daily scans, the tradable population;
#  U = crypto_updown mid/late window, strictly separate), a
#  ladder of models on the same rows:
#
#    price   raw p (maker VWAP of the prior hour, else the
#            last fill; U: of the prior 5 minutes)
#    recal   y ~ a + b·logit(p)                 (THE baseline)
#    lr_meta recal + category/anchor intercepts and slopes +
#            market metadata (activity, staleness, spread,
#            momentum; age / time-to-end for R and U only)
#    lr_flow lr_meta + the wallet-flow features
#    gb_meta LightGBM on the lr_meta inputs, boosting FROM the
#            recal logit (init_score) — nonlinear price use
#    gb_flow gb_meta + the wallet-flow features
#
#  so gb_flow − gb_meta (and lr_flow − lr_meta) is the value
#  of the flow beyond everything the price and the market's
#  own tape already say.
#
#  Protocol: fit on train, pick C / LightGBM settings /
#  rounds on valid, refit on train+valid, score test. No
#  setting was ever chosen on test; the R and T numbers come
#  from one run, U from a rerun (SIG_FAMILIES=U) after its
#  price was moved to the 5-minute VWAP because the first
#  TRAIN fit showed a recal slope of 2.5. Δ log-loss / Brier
#  vs recal with event-clustered bootstrap CIs.
#
#  Outputs: results/metrics_*.csv, results/lgb_importance.csv,
#  results/flow_effects.csv (one-at-a-time offset logits),
#  results/flow_by_price.csv (y − p by price bin × flow side),
#  results/calibration_test.csv, results/models/* (the
#  fitted artifacts + feature lists), cache/preds_<fam>.parquet
#  (valid + test predictions for the backtest).
#
#  LightGBM needs libgomp.so.1, which the research image
#  lacks: lib/libgomp.so.1 links to the copy scikit-learn
#  vendors inside the image, hence the LD_LIBRARY_PATH.
#
#  The OMP / OPENBLAS caps keep BLAS inside the 2-core budget.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -e LD_LIBRARY_PATH=/research/signals/lib \
#      -e OMP_NUM_THREADS=2 -e OPENBLAS_NUM_THREADS=2 \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/signals/05_models.py
############################################################


import importlib
import json
import os
import time

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
# not statsmodels.api — its tsa import breaks on the image's
# pandas 3; the GLM module alone is fine
from statsmodels.genmod.families import Binomial
from statsmodels.genmod.generalized_linear_model import GLM

from signals_lib import (CACHE, FEATURES_DIR, MARKETS_PATH, MM_MAKER, MM_TWO, NEW_AGE, P_CLIP, RESULTS, SETS,
                         SKILL_CUTS, THREADS, TRAIN_END, U_TRAIN_END, VALID_END, WHALE_USD, cluster_index, logit,
                         metric_table, open_con, save)

skill = importlib.import_module("03_skill")

MODELS_DIR = f"{RESULTS}/models"

# SIG_FAMILIES=U reruns a subset; its rows replace that
# family's rows in the existing results tables
FAMILIES = os.environ.get("SIG_FAMILIES", "U,T,R").split(",")

# the skilled set the headline models use (08_robustness.py
# swaps it for the variants)
TOP = "top"

CATEGORIES = ["sports", "politics", "crypto_other", "economics", "weather", "culture", "other"]
UD_HORIZONS = ["5m", "15m", "1h", "4h", "1d"]

LR_C = [0.003, 0.03, 0.3]
GB_GRID = [{"num_leaves": nl, "min_data_in_leaf": md} for nl in (15, 63) for md in (300, 2000)]
GB_BASE = {"objective": "binary", "learning_rate": 0.05, "feature_fraction": 0.7, "bagging_fraction": 0.7,
           "bagging_freq": 1, "lambda_l2": 10.0, "num_threads": THREADS, "verbose": -1, "seed": 7}
GB_ROUNDS = 2000

# the flow features of the one-at-a-time effect regressions
EFFECT_COLS = ["fl_top_1h", "fl_top_24h", "fl_top_open", "tf_top_24h", "imb_top_24h", "cnt_top", "pos_top",
               "share_top", "fl_bot_24h", "cnt_bot", "pos_bot", "swf_24h", "whale_24h", "newf_24h", "ofi_1h", "ofi_24h"]

PRICE_BINS = [0, 0.05, 0.15, 0.35, 0.65, 0.85, 0.95, 1.0000001]

# a set "net-bought" / "net-sold" in flow_by_price when its
# 24h net flow is at least this many USD either way
MIN_FLOW = 200.0








############################################################
# load_panel
############################################################
#
# The feature rows of one family joined to their market
# (outcome, category, event, dates) — only the skilled sets
# in `sets` (memory: the variants are 08's business) — with
# the split label
# (see signals_lib's header) and the bootstrap cluster.
# Purged rows (a market straddling a split boundary) are
# dropped here, as are the (rare) rows without a price. U
# (crypto_updown) trains before U_TRAIN_END instead of
# TRAIN_END — its markets barely exist earlier — and its p
# is the maker VWAP of the prior 5 MINUTES (else the last
# fill): a 5–15 minute window's prior hour is mostly the
# pre-window ~0.5 prints (first fit: recal slope 2.5).
#
# Used by:
#   - main (below)
#   - 06_backtest.py — load_rows
#   - 08_robustness.py
############################################################

def load_panel(con, fam, sets=("top", "bot")):
    drop = [f"{c}_{j}_{w}" for j in SETS if j not in sets for c, w in [("fl", "5m"), ("fl", "1h"), ("fl", "24h"),
                                                                       ("fl", "open"), ("vo", "24h"), ("vo", "open")]]
    drop += [f"{c}_{j}" for j in SETS if j not in sets for c in ("nl", "ns", "pos")]
    excl = f"EXCLUDE ({', '.join(drop)})" if drop else ""
    df = con.execute(f"""
        SELECT f.* {excl}, m.win1 AS y, m.category, m.neg_risk::INTEGER AS neg_risk, m.ud_h,
               coalesce(m.event_id, m.condition_id) AS cluster, m.t0, m.t_last, m.end_epoch
        FROM read_parquet('{FEATURES_DIR}/*.parquet') f
        JOIN read_parquet('{MARKETS_PATH}') m USING (mkt)
        WHERE f.fam = '{fam}'
    """).df()
    if fam == "U":
        df["p"] = df.p_vwap5m.fillna(df.p_last).clip(0, 1)
    tr_end = U_TRAIN_END if fam == "U" else TRAIN_END
    df["split"] = np.select([df.t_last < tr_end, (df.t >= tr_end) & (df.t_last < VALID_END), df.t >= VALID_END],
                            ["train", "valid", "test"], "purged")
    return df[(df.split != "purged") & df.p.notna()].reset_index(drop=True)








############################################################
# slog
############################################################
#
# Signed log for heavy-tailed USD / token amounts:
# sign(x)·log(1 + |x|/scale) — linear near 0, log in the
# tails, odd, so a net-long and a net-short flow of equal
# size get opposite values.
#
# Used by:
#   - design (below)
############################################################

def slog(x, scale=100.0):
    x = np.asarray(x, dtype=float)
    return np.sign(x) * np.log1p(np.abs(x) / scale)








############################################################
# flow_columns
############################################################
#
# The wallet-flow feature names (after design()) for the
# skilled set `top` — skilled flow over 1h / 24h / since
# open (all rows and taker rows), skilled wallets currently
# long / short and their net position, their share of the
# volume, the bottom tier's flow and positions, the
# skill-weighted flow, whale, new-wallet and total taker
# flow. U adds the 5-minute windows.
#
# Used by:
#   - main (below)
#   - 08_robustness.py — the set variants
############################################################

def flow_columns(fam, top=TOP):
    cols = [f"fl_{top}_1h", f"fl_{top}_24h", f"fl_{top}_open", "tf_top_1h", "tf_top_24h", "tf_top_open",
            f"imb_{top}_24h", f"imb_{top}_open", f"share_{top}", f"cnt_{top}", f"nl_{top}", f"ns_{top}",
            f"pos_{top}", "fl_bot_24h", "fl_bot_open", "cnt_bot", "pos_bot",
            "swf_1h", "swf_24h", "swf_open", "whale_24h", "whale_open", "n_whale_open",
            "newf_24h", "newf_open", "newt_24h", "ofi_1h", "ofi_24h", "ofi_open"]
    if top != "top":
        cols = [c for c in cols if not c.startswith("tf_top")]
    if fam == "U":
        cols += [f"fl_{top}_5m", "ofi_5m", "swf_5m"]
    return cols








############################################################
# meta_columns
############################################################
#
# The non-flow inputs (after design()): the price logit,
# the market's own activity, staleness, spread, momentum,
# neg_risk; age and time-to-end only where the decision
# time does not depend on the future (R, U); the category /
# anchor / horizon one-hots for the linear model.
#
# Used by:
#   - main (below)
############################################################

def meta_columns(fam):
    cols = ["lp", "vol_1h", "vol_24h", "vol_open", "nfill_open", "stale", "spread", "spread_na",
            "mom_1h", "mom_6h", "mom_24h", "neg_risk"]
    if fam in ("R", "U"):
        cols += ["age", "tte"]
    if fam == "U":
        cols += ["vol_5m"]
    return cols








############################################################
# design
############################################################
#
# Model inputs from the raw feature frame. Amounts go
# through slog, volumes through log1p, imbalances are flow /
# (all-row volume + $100), counts become long − short; the
# group one-hots (category for R/T, horizon for U, anchor
# for T/U) and their interactions with lp let the linear
# baselines recalibrate per group. `cat` is the integer
# group code LightGBM gets as a categorical.
#
# Used by:
#   - main (below)
#   - 08_robustness.py
############################################################

def design(df, fam, tops=(TOP,)):
    X = pd.DataFrame(index=df.index)


    # STEP 1: price and the market's own tape
    # =======================================
    X["lp"] = logit(df.p)
    for c in ["vol_1h", "vol_24h", "vol_open", "nfill_open", "vol_5m"]:
        X[c] = np.log1p(df[c].clip(lower=0))
    X["stale"] = np.log1p(df.stale.clip(lower=0) / 60)
    sp = (df.ask1h - df.bid1h)
    X["spread_na"] = sp.isna().astype(float)
    X["spread"] = sp.fillna(0).clip(-0.5, 0.5)
    for c in ["mom_1h", "mom_6h", "mom_24h"]:
        X[c] = df[c].fillna(0).clip(-6, 6)
    X["neg_risk"] = df.neg_risk.fillna(0).astype(float)
    X["age"] = np.log1p((df.t - df.t0).clip(lower=0) / 3600)
    X["tte"] = np.nan_to_num(slog(df.end_epoch - df.t, 3600))


    # STEP 2: wallet flow
    # ===================
    for top in set(tops) | {"bot"}:
        for w in ["5m", "1h", "24h", "open"]:
            X[f"fl_{top}_{w}"] = slog(df[f"fl_{top}_{w}"])
        X[f"imb_{top}_24h"] = df[f"fl_{top}_24h"] / (df.all_24h + 100)
        X[f"imb_{top}_open"] = df[f"fl_{top}_open"] / (df.all_open + 100)
        X[f"share_{top}"] = df[f"vo_{top}_open"] / (df.all_open + 100)
        X[f"cnt_{top}"] = df[f"nl_{top}"] - df[f"ns_{top}"]
        X[f"nl_{top}"] = np.log1p(df[f"nl_{top}"].clip(lower=0))
        X[f"ns_{top}"] = np.log1p(df[f"ns_{top}"].clip(lower=0))
        X[f"pos_{top}"] = slog(df[f"pos_{top}"])
    for c in ["tf_top", "swf", "whale", "newf", "newt", "ofi"]:
        for w in ["5m", "1h", "24h", "open"]:
            X[f"{c}_{w}"] = slog(df[f"{c}_{w}"])
    X["n_whale_open"] = np.log1p(df.n_whale_open)


    # STEP 3: groups — one-hots, lp interactions, LightGBM code
    # =========================================================
    groups = UD_HORIZONS if fam == "U" else CATEGORIES
    gcol = df.ud_h if fam == "U" else df.category
    X["cat"] = pd.Categorical(gcol, categories=groups).codes
    onehots = []
    for g in groups[1:]:
        X[f"g_{g}"] = (gcol == g).astype(float)
        X[f"glp_{g}"] = X[f"g_{g}"] * X.lp
        onehots += [f"g_{g}", f"glp_{g}"]
    if fam in ("T", "U"):
        anchors = sorted(df.anchor.unique())
        X["anc"] = pd.Categorical(df.anchor, categories=anchors).codes
        for a in anchors[1:]:
            X[f"a_{a}"] = (df.anchor == a).astype(float)
            X[f"alp_{a}"] = X[f"a_{a}"] * X.lp
            onehots += [f"a_{a}", f"alp_{a}"]
    return X.astype("float32").fillna(0.0), onehots








############################################################
# fit_lr
############################################################
#
# L2 logistic regression on standardized inputs (means /
# SDs from the fitting rows, returned for the production
# artifact). The recal baseline is the same fit on lp alone
# with a negligible penalty.
#
# Used by:
#   - select_and_fit (below)
#   - 08_robustness.py — the recal inits, walk_forward
############################################################

def fit_lr(X, y, cols, C):
    mu = X[cols].mean()
    sd = X[cols].std().replace(0, 1)
    lr = LogisticRegression(C=C, max_iter=500).fit(((X[cols] - mu) / sd).to_numpy(), y)
    return {"cols": cols, "mu": mu, "sd": sd, "lr": lr}








############################################################
# predict_lr
############################################################
#
# Probabilities of a fit_lr model on new rows (same
# standardization as the fit).
#
# Used by:
#   - select_and_fit (below)
#   - 08_robustness.py — the recal inits, walk_forward
############################################################

def predict_lr(m, X):
    return m["lr"].predict_proba(((X[m["cols"]] - m["mu"]) / m["sd"]).to_numpy())[:, 1]








############################################################
# fit_gb
############################################################
#
# LightGBM boosting from `init` (the recal logit): with a
# validation set it early-stops and returns the best round;
# without one it trains exactly `rounds` rounds (the refit).
#
# Used by:
#   - select_and_fit (below)
#   - 08_robustness.py — refit, walk_forward
############################################################

def fit_gb(X, y, init, cols, params, rounds=GB_ROUNDS, Xv=None, yv=None, initv=None):
    cat = [c for c in ("cat", "anc") if c in cols]
    dtr = lgb.Dataset(X[cols], y, init_score=init, categorical_feature=cat, free_raw_data=False)
    p = {**GB_BASE, **params}
    if Xv is None:
        return lgb.train(p, dtr, num_boost_round=rounds)
    dva = lgb.Dataset(Xv[cols], yv, init_score=initv, categorical_feature=cat, reference=dtr)
    return lgb.train(p, dtr, num_boost_round=rounds, valid_sets=[dva],
                     callbacks=[lgb.early_stopping(100, verbose=False)])








############################################################
# predict_gb
############################################################
#
# Probabilities of a fit_gb booster on rows with their own
# init logit (LightGBM does not store init_score).
#
# Used by:
#   - select_and_fit (below)
#   - 08_robustness.py — refit, walk_forward
############################################################

def predict_gb(bst, X, init, cols, rounds=None):
    raw = bst.predict(X[cols], raw_score=True, num_iteration=rounds) + init
    return 1 / (1 + np.exp(-raw))








############################################################
# ll
############################################################
#
# Mean log-loss of probabilities q (clipped like prices).
#
# Used by:
#   - select_and_fit (below)
############################################################

def ll(y, q):
    q = np.clip(q, 0.005, 0.995)
    return float(-np.mean(y * np.log(q) + (1 - y) * np.log(1 - q)))








############################################################
# select_and_fit
############################################################
#
# The whole ladder for one family: fits every model on
# train, selects C / LightGBM settings on valid, refits on
# train+valid and predicts test. Returns the prediction
# frame (valid rows predicted by the train fits, test rows
# by the refits), the refitted artifacts and the selection
# log.
#
# Used by:
#   - main (below)
############################################################

def select_and_fit(df, X, fam, meta, flow, log_tag=""):
    tr, va, te = (df.split == s for s in ("train", "valid", "test"))
    trva = tr | va
    y = df.y.to_numpy()
    out = pd.DataFrame({"rid": df.rid, "split": df.split})
    arts, sel = {}, []


    # STEP 1: price and recal baselines
    # =================================
    out["price"] = np.clip(df.p, 0.005, 0.995)
    rc = fit_lr(X[tr], y[tr], ["lp"], 1e4)
    rc2 = fit_lr(X[trva], y[trva], ["lp"], 1e4)
    out["recal"] = np.where(te, predict_lr(rc2, X), predict_lr(rc, X))
    init_tr = logit(predict_lr(rc, X))
    init_te = logit(predict_lr(rc2, X))
    arts["recal"] = rc2


    # STEP 2: linear ladder, C chosen on valid
    # ========================================
    for name, cols in [("lr_meta", meta), ("lr_flow", meta + flow)]:
        best = None
        for C in LR_C:
            m = fit_lr(X[tr], y[tr], cols, C)
            score = ll(y[va], predict_lr(m, X[va]))
            sel.append({"fam": fam, "tag": log_tag, "model": name, "C": C, "valid_ll": score})
            if best is None or score < best[0]:
                best = (score, C, m)
        m2 = fit_lr(X[trva], y[trva], cols, best[1])
        out[name] = np.where(te, predict_lr(m2, X), predict_lr(best[2], X))
        arts[name] = m2
        arts[f"{name}_C"] = best[1]


    # STEP 3: LightGBM ladder, settings + rounds on valid
    # ===================================================
    meta_gb = [c for c in meta if not c.startswith(("g_", "glp_", "a_", "alp_"))] + ["cat"] + (["anc"] if fam != "R" else [])
    flow_gb = meta_gb + flow
    for name, cols in [("gb_meta", meta_gb), ("gb_flow", flow_gb)]:
        best = None
        for params in GB_GRID:
            bst = fit_gb(X[tr], y[tr], init_tr[tr], cols, params, Xv=X[va], yv=y[va], initv=init_tr[va])
            score = ll(y[va], predict_gb(bst, X[va], init_tr[va], cols, bst.best_iteration))
            sel.append({"fam": fam, "tag": log_tag, "model": name, **params, "rounds": bst.best_iteration, "valid_ll": score})
            if best is None or score < best[0]:
                best = (score, params, bst)
        rounds = max(best[2].best_iteration, 1)
        pv = predict_gb(best[2], X, init_tr, cols, rounds)
        bst2 = fit_gb(X[trva], y[trva], init_te[trva], cols, best[1], rounds=rounds)
        out[name] = np.where(te, predict_gb(bst2, X, init_te, cols), pv)
        arts[name] = bst2
        arts[f"{name}_cols"] = cols
        arts[f"{name}_params"] = {**best[1], "rounds": rounds}
    return out, arts, pd.DataFrame(sel)








############################################################
# flow_effects
############################################################
#
# The simplest "beyond price" test, one flow feature at a
# time: logit P(y) = logit(recal) + β·z(x), with z the
# feature standardized on the fitting rows and event-
# clustered standard errors — β is the shift in log-odds per
# SD of the feature, holding the (recalibrated) price fixed.
#
# Used by:
#   - main (below)
############################################################

def flow_effects(df, X, preds, fam, cols):
    rows = []
    for split in ["train", "valid", "test"]:
        s = (df.split == split).to_numpy()
        off = logit(preds.recal.to_numpy()[s])
        y = df.y.to_numpy()[s]
        groups = pd.factorize(df.cluster[s])[0]
        for c in cols:
            x = X[c].to_numpy()[s].astype(float)
            if np.nanstd(x) == 0:
                continue
            z = (x - x.mean()) / x.std()
            try:
                r = GLM(y, np.column_stack([np.ones(len(z)), z]), family=Binomial(), offset=off).fit(
                    cov_type="cluster", cov_kwds={"groups": groups})
            except Exception as e:  # noqa: BLE001 — separation etc.: report and move on
                print(f"flow_effects {fam}/{split}/{c}: {e}")
                continue
            b, se = r.params[1], r.bse[1]
            rows.append({"fam": fam, "split": split, "feature": c, "n": int(s.sum()), "beta": b,
                         "lo": b - 1.96 * se, "hi": b + 1.96 * se, "z": b / se, "nonzero_share": float(np.mean(x != 0))})
    return pd.DataFrame(rows)








############################################################
# flow_by_price
############################################################
#
# The model-free view of "beyond price": within each price
# bin, the mean realized y − p for rows where a set's
# wallets net-BOUGHT token1 over the last 24h (flow >=
# +$MIN_FLOW), net-SOLD (<= −$MIN_FLOW) or had no such flow,
# with event-bootstrap CIs. If flow carried nothing beyond
# the price, all three would be ~equal in every bin.
#
# Used by:
#   - main (below)
############################################################

def flow_by_price(df, fam):
    rows = []
    d = df[df.split.isin(["valid", "test"])].copy()
    d["pbin"] = pd.cut(d.p, PRICE_BINS, right=False).astype(str)
    d["r"] = d.y - d.p
    for col in ["fl_top_24h", "fl_bot_24h", "tf_top_24h", "whale_24h", "newf_24h", "ofi_24h"]:
        d["side"] = np.select([d[col] >= MIN_FLOW, d[col] <= -MIN_FLOW], ["buy", "sell"], "none")
        for (split, pb, side), g in d.groupby(["split", "pbin", "side"]):
            if len(g) < 100:
                continue
            codes, k = cluster_index(g.cluster)
            sr = np.bincount(codes, weights=g.r.to_numpy(), minlength=k)
            sn = np.bincount(codes, minlength=k).astype(float)
            rng = np.random.default_rng(1)
            reps = [(w * sr).sum() / (w * sn).sum() for w in rng.poisson(1.0, (200, k))]
            rows.append({"fam": fam, "flow": col, "split": split, "pbin": pb, "side": side, "n": len(g), "events": k,
                         "mean_p": g.p.mean(), "mean_y": g.y.mean(), "y_minus_p": g.r.mean(),
                         "lo": np.percentile(reps, 2.5), "hi": np.percentile(reps, 97.5)})
    return pd.DataFrame(rows)








############################################################
# save_artifacts
############################################################
#
# The production artifacts of one family: LightGBM models
# as text files, the linear models as JSON (coefficients on
# standardized inputs + the standardization), the
# selections, and the feature lists.
#
# Used by:
#   - main (below)
############################################################

def save_artifacts(arts, fam):
    os.makedirs(MODELS_DIR, exist_ok=True)
    spec = {"family": fam}
    for name in ["recal", "lr_meta", "lr_flow"]:
        m = arts[name]
        spec[name] = {"C": arts.get(f"{name}_C"), "intercept": float(m["lr"].intercept_[0]),
                      "coef": dict(zip(m["cols"], map(float, m["lr"].coef_[0]))),
                      "mean": {k: float(v) for k, v in m["mu"].items()}, "sd": {k: float(v) for k, v in m["sd"].items()}}
    for name in ["gb_meta", "gb_flow"]:
        arts[name].save_model(f"{MODELS_DIR}/lgb_{name}_{fam}.txt")
        spec[name] = {"file": f"lgb_{name}_{fam}.txt", "features": arts[f"{name}_cols"], "params": arts[f"{name}_params"],
                      "init_score": "logit(recal)"}
    with open(f"{MODELS_DIR}/spec_{fam}.json", "w") as fh:
        json.dump(spec, fh, indent=1)








############################################################
# save_merged
############################################################
#
# save() for a table with a `fam` column that keeps the rows
# of families this run did not recompute (a SIG_FAMILIES
# subset rerun replaces only its own families' rows).
#
# Used by:
#   - main (below)
############################################################

def save_merged(df, name):
    path = f"{RESULTS}/{name}.csv"
    if os.path.exists(path):
        old = pd.read_csv(path)
        df = pd.concat([old[~old.fam.isin(FAMILIES)], df], ignore_index=True)
    save(df, name)








############################################################
# save_feature_spec
############################################################
#
# results/models/feature_spec.json — the frozen constants a
# production job needs besides the models: the skill score
# (V0, cap, eligibility, tier cuts per domain, market-maker
# and hyperactive rules), the whale / new-wallet thresholds
# and each family's model feature lists (a subset rerun
# keeps the other families' lists).
#
# Used by:
#   - main (below)
############################################################

def save_feature_spec(feature_lists):
    path = f"{MODELS_DIR}/feature_spec.json"
    if os.path.exists(path):
        feature_lists = {**json.load(open(path)).get("features", {}), **feature_lists}
    spec = {"skill": {"formula": "sum(least(pnl_m, CAP*vol_m)) / (sum(vol_m) + V0) over resolved markets known before the week",
                      "V0": skill.V0, "CAP": skill.CAP, "N_MIN": skill.N_MIN, "cuts": SKILL_CUTS,
                      "mm_like": {"maker_share_ge": MM_MAKER, "two_share_ge": MM_TWO}, "sets": SETS},
            "whale_usd": WHALE_USD, "new_wallet_age_s": NEW_AGE, "p_clip": P_CLIP,
            "features": feature_lists}
    with open(path, "w") as fh:
        json.dump(spec, fh, indent=1)








############################################################
# report
############################################################
#
# All metric tables of one family from its prediction
# frame: overall per split (and per anchor), test per
# category / horizon, test per price bin, and the test
# reliability curve of recal vs gb_flow.
#
# Used by:
#   - main (below)
############################################################

def report(df, preds, fam):
    d = df[["rid", "mkt", "y", "cluster", "anchor", "category", "ud_h", "p"]].merge(preds, on="rid")
    models = {m: m for m in ["price", "recal", "lr_meta", "lr_flow", "gb_meta", "gb_flow"]}
    tabs = {}
    tabs["overall"] = metric_table(d, models, "recal", ["split"]).assign(fam=fam)
    tabs["anchor"] = metric_table(d[d.split != "train"], models, "recal", ["split", "anchor"]).assign(fam=fam)
    te = d[d.split == "test"].copy()
    gcol = "ud_h" if fam == "U" else "category"
    tabs["group"] = metric_table(te, models, "recal", [gcol]).rename(columns={gcol: "group"}).assign(fam=fam)
    te["pbin"] = pd.cut(te.p, PRICE_BINS, right=False).astype(str)
    tabs["pricebin"] = metric_table(te, {k: models[k] for k in ["recal", "gb_meta", "gb_flow"]}, "recal", ["pbin"]).assign(fam=fam)
    rel = []
    for m in ["recal", "gb_flow"]:
        te["b"] = pd.qcut(te[m].rank(method="first"), 10, labels=False)
        g = te.groupby("b").agg(q=(m, "mean"), y=("y", "mean"), n=("y", "size")).reset_index()
        rel.append(g.assign(model=m, fam=fam))
    tabs["reliability"] = pd.concat(rel)
    return tabs








if __name__ == "__main__":
    con = open_con()
    all_tabs, sels, effs, imps, fbp, flists = {}, [], [], [], [], {}
    for fam in FAMILIES:
        t = time.time()
        df = load_panel(con, fam)
        print(f"\n#### {fam}: {len(df):,} rows, {df.mkt.nunique():,} markets, splits {df.split.value_counts().to_dict()}", flush=True)
        X, onehots = design(df, fam)
        meta = meta_columns(fam) + onehots
        flow = flow_columns(fam)
        preds, arts, sel = select_and_fit(df, X, fam, meta, flow)
        sels.append(sel)
        save_artifacts(arts, fam)
        flists[fam] = {"meta": meta, "flow": flow, "gb_flow": arts["gb_flow_cols"]}
        preds.to_parquet(f"{CACHE}/preds_{fam}.parquet", index=False)
        for name, tab in report(df, preds, fam).items():
            all_tabs.setdefault(name, []).append(tab)
        effs.append(flow_effects(df, X, preds, fam, EFFECT_COLS + (["fl_top_5m", "ofi_5m"] if fam == "U" else [])))
        fbp.append(flow_by_price(df, fam))
        imp = arts["gb_flow"].feature_importance("gain")
        imps.append(pd.DataFrame({"fam": fam, "feature": arts["gb_flow_cols"], "gain": imp / imp.sum()}).sort_values("gain", ascending=False))
        print(f"#### {fam} done in {time.time() - t:.0f}s", flush=True)
    for name, tabs in all_tabs.items():
        save_merged(pd.concat(tabs, ignore_index=True), f"metrics_{name}" if name != "reliability" else "calibration_test")
    save_feature_spec(flists)
    save_merged(pd.concat(sels, ignore_index=True), "model_selection")
    save_merged(pd.concat(effs, ignore_index=True), "flow_effects")
    save_merged(pd.concat(fbp, ignore_index=True), "flow_by_price")
    save_merged(pd.concat(imps, ignore_index=True), "lgb_importance")
