############################################################
#  [*] signals/09_freshness — where does the model's gain live?
#
#  Evaluation only (no fitting): the 05_models.py predictions
#  of the R and T families, sliced by how stale the market's
#  last maker fill was at decision time (<= 5 min, 5 min–1 h,
#  1–24 h, > 24 h) and by calendar month, with the paired
#  Δ log-loss of
#
#    flow = gb_flow − gb_meta   (what the wallet flow adds)
#    meta = gb_meta − recal     (what price shape + tape add)
#
#  and event-bootstrap CIs. A fresh last fill is the only
#  price a trader can act on; a stale one is not a price.
#
#  Outputs: results/freshness.csv, results/by_month.csv.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -e LD_LIBRARY_PATH=/research/signals/lib \
#      -e OMP_NUM_THREADS=2 -e OPENBLAS_NUM_THREADS=2 \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/signals/09_freshness.py
############################################################


import importlib

import numpy as np
import pandas as pd

from signals_lib import CACHE, open_con, paired_delta, row_losses, save

models = importlib.import_module("05_models")

STALE_EDGES = [-1, 300, 3600, 86400, np.inf]
STALE_LABELS = ["<=5m", "5m-1h", "1h-24h", ">24h"]








############################################################
# deltas
############################################################
#
# The flow and meta increments (and gb_flow vs recal) on one
# slice of rows, as result rows with bootstrap CIs.
#
# Used by:
#   - main (below)
############################################################

def deltas(g, **keys):
    ll = {m: row_losses(g.y, g[m])[0] for m in ("recal", "gb_meta", "gb_flow")}
    out = []
    for name, a, b in [("flow", "gb_flow", "gb_meta"), ("meta", "gb_meta", "recal"), ("total", "gb_flow", "recal")]:
        d = paired_delta(ll[a], ll[b], g.cluster, B=300)
        out.append({**keys, "increment": name, "n": len(g), "ll_ref": ll[b].mean(), "d_ll": d["delta"],
                    "d_ll_lo": d["lo"], "d_ll_hi": d["hi"], "d_ll_rel": d["rel"]})
    return out








if __name__ == "__main__":
    con = open_con()
    fresh, month = [], []
    for fam in ["R", "T"]:
        df = models.load_panel(con, fam)
        df = df[df.split.isin(["valid", "test"])]
        preds = pd.read_parquet(f"{CACHE}/preds_{fam}.parquet").drop(columns=["split"])
        d = df[["rid", "y", "cluster", "split", "t", "stale"]].merge(preds, on="rid")
        d["bucket"] = pd.cut(d.stale, STALE_EDGES, labels=STALE_LABELS).astype(str)
        d["month"] = pd.to_datetime(d.t, unit="s").dt.strftime("%Y-%m")
        for (split, b), g in d.groupby(["split", "bucket"]):
            fresh += deltas(g, fam=fam, split=split, stale=b, share=len(g) / (d.split == split).sum())
        for m, g in d.groupby("month"):
            month += [r for r in deltas(g, fam=fam, month=m) if r["increment"] == "flow"]
    save(pd.DataFrame(fresh), "freshness")
    save(pd.DataFrame(month), "by_month")
