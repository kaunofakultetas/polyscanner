############################################################
#  [*] signals/08_robustness — is the flow signal fragile?
#
#  Post-hoc sensitivity of the headline gb_flow model (R and
#  T families), every variant refit with the FROZEN settings
#  and rounds 05_models.py chose on valid (no re-selection).
#  First the headline increment itself (main: 05's gb_flow
#  vs gb_meta on the same rows, overall, per category and on
#  the FRESH rows only — last fill <= 5 min / 1 h before t,
#  the ones a trader could act on), then:
#
#    set=<v>        the skilled set swapped for top1 (q99
#                   cut), top10 (q90), topnomm (market-
#                   maker-like wallets removed), topnoact
#                   (hyperactive wallets removed)
#    only=skill     meta + skill-labeled flow only (top /
#                   bottom sets, skill-weighted flow)
#    only=generic   meta + skill-free flow only (whales, new
#                   wallets, total taker imbalance)
#    wf=<period>    walk-forward: gb_meta and gb_flow refit
#                   on everything resolved before the period,
#                   scored on the period (2025H1, 2025H2 =
#                   valid, 2026 = test)
#
#  Each variant is reported on valid AND test as Δ log-loss
#  vs gb_meta (the same-rows price+metadata model; the set
#  and attribution refits also vs the headline gb_flow) with
#  event-bootstrap CIs. These rows touch the test period
#  again, so they are sensitivity checks, never selection:
#  6 refit variants + 3 walk-forward periods per family (R,
#  T), plus the evaluation-only slices of the headline. The
#  set variants lack the taker-flow columns (computed for
#  `top` only), a small handicap against the headline.
#
#  LightGBM needs libgomp.so.1, which the research image
#  lacks: lib/libgomp.so.1 links to the copy scikit-learn
#  vendors inside the image, hence the LD_LIBRARY_PATH.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -e LD_LIBRARY_PATH=/research/signals/lib \
#      -e OMP_NUM_THREADS=2 -e OPENBLAS_NUM_THREADS=2 \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/signals/08_robustness.py
############################################################


import importlib
import json
import time

import numpy as np
import pandas as pd

from signals_lib import CACHE, RESULTS, logit, open_con, paired_delta, row_losses, save

models = importlib.import_module("05_models")

VARIANT_SETS = ["top1", "top10", "topnomm", "topnoact"]

# freshness slices of the headline increment: rows whose last
# maker fill is at most this old (s) — the tradable ones
FRESH = [300, 3600]

# walk-forward periods: (label, fit on t_last < start, score
# start <= t and t_last < end)
WF = [("2025H1", 1735689600, 1751328000), ("2025H2", 1751328000, 1767225600), ("2026", 1767225600, 1777377000)]








############################################################
# skill_split
############################################################
#
# The main flow list split into its skill-labeled part and
# the skill-free rest (whales, new wallets, total taker
# imbalance).
#
# Used by:
#   - main (below)
############################################################

def skill_split(flow):
    generic = [c for c in flow if c.startswith(("whale", "n_whale", "newf", "newt", "ofi"))]
    return [c for c in flow if c not in generic], generic








############################################################
# refit
############################################################
#
# gb with frozen settings: fit on train → predict valid,
# fit on train+valid → predict test, each boosting from the
# recal logit fitted on the same rows (init_tr = recal on
# train, init_te = recal on train+valid — as 05_models.py).
#
# Used by:
#   - main (below)
############################################################

def refit(df, X, init_tr, init_te, cols, params):
    tr, va, te = (df.split == s for s in ("train", "valid", "test"))
    y = df.y.to_numpy()
    rounds = params["rounds"]
    p = {k: v for k, v in params.items() if k != "rounds"}
    b1 = models.fit_gb(X[tr], y[tr], init_tr[tr], cols, p, rounds=rounds)
    b2 = models.fit_gb(X[tr | va], y[tr | va], init_te[tr | va], cols, p, rounds=rounds)
    return np.where(te, models.predict_gb(b2, X, init_te, cols), models.predict_gb(b1, X, init_tr, cols))








############################################################
# walk_forward
############################################################
#
# One walk-forward period: recal, gb_meta and gb_flow all
# refit on markets resolved before `start`, scored on rows
# with start <= t and t_last < end.
#
# Used by:
#   - main (below)
############################################################

def walk_forward(df, X, meta_gb, flow_gb, spec, start, end):
    fit = (df.t_last < start).to_numpy()
    sc = ((df.t >= start) & (df.t_last < end)).to_numpy()
    y = df.y.to_numpy()
    rc = models.fit_lr(X[fit], y[fit], ["lp"], 1e4)
    init = logit(models.predict_lr(rc, X))
    out = {"recal": models.predict_lr(rc, X[sc])}
    for name, cols in [("gb_meta", meta_gb), ("gb_flow", flow_gb)]:
        prm = dict(spec[name]["params"])
        rounds = prm.pop("rounds")
        bst = models.fit_gb(X[fit], y[fit], init[fit], cols, prm, rounds=rounds)
        out[name] = models.predict_gb(bst, X[sc], init[sc], cols)
    return sc, out








############################################################
# delta_row
############################################################
#
# Δ log-loss of q vs the reference q_ref on the given rows,
# with the event-bootstrap CI, as one result row.
#
# Used by:
#   - main (below)
############################################################

def delta_row(y, q, q_ref, clusters, **keys):
    l1, _ = row_losses(y, q)
    l0, _ = row_losses(y, q_ref)
    d = paired_delta(l1, l0, clusters, B=300)
    return {**keys, "n": len(y), "ll_ref": l0.mean(), "ll": l1.mean(), "d_ll": d["delta"], "d_ll_lo": d["lo"],
            "d_ll_hi": d["hi"], "d_ll_rel": d["rel"], "p_boot": d["p_boot"]}








if __name__ == "__main__":
    con = open_con()
    rows = []
    for fam in ["R", "T"]:
        t = time.time()
        spec = json.load(open(f"{RESULTS}/models/spec_{fam}.json"))
        df = models.load_panel(con, fam, sets=["top", "bot"] + VARIANT_SETS)
        X, onehots = models.design(df, fam, tops=["top"] + VARIANT_SETS)
        preds = df[["rid"]].merge(pd.read_parquet(f"{CACHE}/preds_{fam}.parquet"), on="rid", how="left")
        tr, trva = (df.split == "train").to_numpy(), df.split.isin(["train", "valid"]).to_numpy()
        init_tr = logit(models.predict_lr(models.fit_lr(X[tr], df.y[tr], ["lp"], 1e4), X))
        init_te = logit(models.predict_lr(models.fit_lr(X[trva], df.y[trva], ["lp"], 1e4), X))
        meta_gb = spec["gb_meta"]["features"]
        flow_main = models.flow_columns(fam)
        params = spec["gb_flow"]["params"]


        # STEP 1: the headline increment — gb_flow vs gb_meta of
        # 05_models.py on the same rows — then the skilled-set
        # variants and the flow attribution
        # ======================================================
        for split in ["valid", "test"]:
            s = (df.split == split).to_numpy()
            rows.append(delta_row(df.y[s].to_numpy(), preds.gb_flow[s].to_numpy(), preds.gb_meta[s].to_numpy(),
                                  df.cluster[s], fam=fam, variant="main", split=split, ref="gb_meta"))
            for cat, g in df[s].groupby("category"):
                ix = g.index.to_numpy()
                rows.append(delta_row(g.y.to_numpy(), preds.gb_flow.to_numpy()[ix], preds.gb_meta.to_numpy()[ix],
                                      g.cluster, fam=fam, variant=f"main:{cat}", split=split, ref="gb_meta"))
            for cap in FRESH:
                f = s & (df.stale <= cap).to_numpy()
                for ref in ["gb_meta", "recal"]:
                    rows.append(delta_row(df.y[f].to_numpy(), preds.gb_flow[f].to_numpy(), preds[ref][f].to_numpy(),
                                          df.cluster[f], fam=fam, variant=f"main:fresh<={cap}s", split=split, ref=ref))
        variants = {f"set={v}": models.flow_columns(fam, top=v) for v in VARIANT_SETS}
        sk, gen = skill_split(flow_main)
        variants["only=skill"] = sk
        variants["only=generic"] = gen
        for name, flow in variants.items():
            q = refit(df, X, init_tr, init_te, meta_gb + flow, params)
            for split in ["valid", "test"]:
                s = (df.split == split).to_numpy()
                rows.append(delta_row(df.y[s].to_numpy(), q[s], preds.gb_meta[s].to_numpy(), df.cluster[s],
                                      fam=fam, variant=name, split=split, ref="gb_meta"))
                rows.append(delta_row(df.y[s].to_numpy(), q[s], preds.gb_flow[s].to_numpy(), df.cluster[s],
                                      fam=fam, variant=name, split=split, ref="gb_flow_main"))
            print(f"{fam} {name} done ({time.time() - t:.0f}s)", flush=True)


        # STEP 2: walk-forward by period
        # ==============================
        for label, start, end in WF:
            sc, out = walk_forward(df, X, meta_gb, meta_gb + flow_main, spec, start, end)
            y, cl = df.y[sc].to_numpy(), df.cluster[sc]
            rows.append(delta_row(y, out["gb_flow"], out["gb_meta"], cl, fam=fam, variant=f"wf={label}", split=label, ref="gb_meta"))
            rows.append(delta_row(y, out["gb_flow"], out["recal"], cl, fam=fam, variant=f"wf={label}", split=label, ref="recal"))
            rows.append(delta_row(y, out["gb_meta"], out["recal"], cl, fam=fam, variant=f"wf={label}:meta", split=label, ref="recal"))
            print(f"{fam} wf {label} done ({time.time() - t:.0f}s)", flush=True)
    save(pd.DataFrame(rows), "robustness")
