############################################################
#  [*] 05_creation_rule — (asset, horizon, window) at creation
#
#  Validates the creation-time rule on the catalog overlap
#  (every crypto-resolver market discovery saw prepared
#  while the catalog still had its slug):
#
#    registry  — every (asset, horizon) series is prepared by
#                ONE dedicated ERC-4337 smart account (the
#                userOp sender), so sender → (asset, horizon)
#    start     — markets are prepared LEAD ≈ 23h54m before
#                their window: start = H·round((ts + LEAD)/H)
#                with ts the preparation's block timestamp
#                ("round"), plus the per-account sequence
#                repair ("sequence", repair_starts: early
#                preparations fixed, catch-up bursts flagged
#                ambiguous)
#    end       — start + H
#
#  Strict time split: the registry and LEAD are learned on
#  TRAIN (windows starting before SPLIT) and applied once to
#  TEST. Writes
#
#    results/creation_lead.csv        lead-time percentiles
#                                     per horizon × period
#    results/creation_registry.csv    the learned registry
#                                     (sender, asset, horizon,
#                                     n_train, purity)
#    results/creation_accuracy.csv    TEST accuracy per
#                                     horizon × asset (Wilson)
#    results/creation_confusion.csv   true vs predicted series
#    results/creation_start_errors.csv the misplaced starts
#    results/creation_batching.csv    how a slot's markets are
#                                     batched: userOps per
#                                     transaction, bundlers per
#                                     series, the series' rank
#                                     in the slot's order
#    results/resolution_rule.csv      after the fact: the end
#                                     from the resolution time,
#                                     the horizon from the
#                                     creation → resolution span,
#                                     and (pilot day, fetched
#                                     reports) reporter = creator
############################################################


import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "/research/updown_identify")
from identify_common import CACHE, HORIZON_S, RESULTS, wilson  # noqa: E402

# the crypto resolver's report event (topic1 = reporter)
TOPIC_REPORT = "0xc50439cd283e6353c0e168fc9138df7f9d5ef15bd02cc0e63cb80f5e474b2e27"

# TRAIN = windows starting before 2026-04-22 00:00 UTC
SPLIT = 1776816000

# two creations of one account closer than this (s) are a
# catch-up burst (repair_starts)
BURST_S = 60








############################################################
# learn_registry
############################################################
#
# TRAIN rows → one row per sender with its majority series
# and the share of its markets in that series (purity).
#
# Used by:
#   - main (below)
############################################################

def learn_registry(train):
    g = train.groupby(["sender", "asset", "horizon"]).size().rename("n").reset_index()
    tot = g.groupby("sender").n.transform("sum")
    g["purity"] = g.n / tot
    best = g.sort_values("n", ascending=False).drop_duplicates("sender")
    return best.rename(columns={"n": "n_train"}).sort_values(["horizon", "asset"]).reset_index(drop=True)








############################################################
# predict_start
############################################################
#
# The nearest grid point of the series' horizon to
# ts + lead (5m / 15m windows start on their grid; 4h
# windows on the 00/04/…/20 UTC grid).
#
# Used by:
#   - main (below)
############################################################

def predict_start(ts, horizon_s, lead):
    return (np.round((ts + lead) / horizon_s) * horizon_s).astype("int64")








############################################################
# repair_starts
############################################################
#
# One account's creations in chain order → (starts,
# ambiguous flags). An account creates one market per window
# slot, so two of its markets never share a start:
#
#   burst   — creations within BURST_S of each other are a
#             catch-up: a delayed batch executed together
#             with the on-time one (8 episodes in April, 5-16
#             min late). The ORDER inside a burst is random —
#             the late market comes first in only ~40% — so
#             round() is kept (one of each pair is right) and
#             the markets are flagged ambiguous
#   clash   — a creation outside a burst that rounds onto
#             (or before) the account's previous start: an
#             early preparation (2026-04-16, ~200 s early — it
#             belongs to the next slot) or a slow catch-up
#             (2026-04-29, 16 min late — the previous slots)
#             look the same, so it takes the next slot (the
#             early case) and is flagged ambiguous too
#   gap     — a creation that rounds more than one slot past
#             the account's previous start: slots were skipped
#             (an outage) and this may be one of the missing
#             ones (2026-04-29: the first catch-up market came
#             alone, 16 min late) — flagged ambiguous
#
# Burst detection looks ≤ BURST_S ahead — in production the
# flag settles a minute after creation, ~24 h before trading.
#
# Used by:
#   - main (below)
############################################################

def repair_starts(ts, horizon_s, lead):
    ts = list(ts)
    starts, flags = [], []
    for i, t in enumerate(ts):
        r = int(round((t + lead) / horizon_s) * horizon_s)
        burst = (i > 0 and t - ts[i - 1] < BURST_S) or (i + 1 < len(ts) and ts[i + 1] - t < BURST_S)
        clash = not burst and bool(starts) and r <= starts[-1]
        if clash:
            r = starts[-1] + horizon_s
        gap = bool(starts) and r > starts[-1] + horizon_s
        starts.append(r)
        flags.append(burst or clash or gap)
    return starts, flags








############################################################
# main
############################################################
#
# Used by:
#   - run_all.sh
############################################################

def main():
    d = pd.read_parquet(f"{CACHE}/creation_catalog.parquet")
    d = d[d.asset.notna()].copy()
    d["start"] = d.start.astype("int64")
    d["lead"] = d.start - d.ts
    d["period"] = np.where(d.start < SPLIT, "train", "test")
    print(f"catalog preparations with truth: {len(d):,} (train {(d.period == 'train').sum():,}, "
          f"test {(d.period == 'test').sum():,})")


    # STEP 1: lead time per horizon and period
    # ========================================
    q = [0, 0.001, 0.01, 0.05, 0.5, 0.95, 0.99, 0.999, 1]
    lead = d.groupby(["period", "horizon"]).lead.quantile(q).unstack()
    lead.columns = [f"p{c * 100:g}" for c in q]
    lead["n"] = d.groupby(["period", "horizon"]).size()
    lead.reset_index().to_csv(f"{RESULTS}/creation_lead.csv", index=False)
    print(lead.round(0).to_string())
    train = d[d.period == "train"]
    LEAD = float(train.lead.median())
    print(f"LEAD (train median) = {LEAD:.0f} s")


    # STEP 2: the registry, learned on TRAIN only
    # ===========================================
    reg = learn_registry(train)
    reg.to_csv(f"{RESULTS}/creation_registry.csv", index=False)
    print(f"registry: {len(reg)} senders, min purity {reg.purity.min():.4f}")
    print(reg.to_string())


    # STEP 3: TEST — registry lookup + start from the lead
    # ====================================================
    test = d[d.period == "test"].merge(reg[["sender", "asset", "horizon"]].rename(
        columns={"asset": "p_asset", "horizon": "p_horizon"}), on="sender", how="left")
    known = test.p_asset.notna()
    hs = test.p_horizon.map(HORIZON_S).fillna(300)
    test["p_start"] = predict_start(test.ts.values, hs.values, LEAD)
    test = test.sort_values(["block", "log_index"]).reset_index(drop=True)
    test["p_start_seq"] = test.p_start
    test["burst"] = False
    for sender, g in test[known].groupby("sender"):
        h = HORIZON_S[g.p_horizon.iloc[0]]
        st, fl = repair_starts(g.ts.tolist(), h, LEAD)
        test.loc[g.index, "p_start_seq"] = st
        test.loc[g.index, "burst"] = fl
    test["ok_series"] = known & (test.p_asset == test.asset) & (test.p_horizon == test.horizon)
    test["ok_start_round"] = test.p_start == test.start
    test["ok_start"] = test.p_start_seq == test.start
    test["ok"] = test.ok_series & test.ok_start
    nb = ~test.burst
    print(f"TEST: {len(test):,} markets, sender known {known.mean():.4%}, series correct "
          f"{test.ok_series.mean():.4%}, start correct {test.ok_start_round.mean():.4%} (round) / "
          f"{test.ok_start.mean():.4%} (sequence), all {test.ok.mean():.4%}; flagged burst "
          f"{test.burst.mean():.4%}, all correct outside bursts {test.ok[nb].mean():.4%} "
          f"({(~test.ok[nb]).sum()} misses), inside bursts {test.ok[test.burst].mean():.4%}")


    # STEP 4: accuracy tables, confusion and the start misses
    # =======================================================
    rows = []
    for (h, a), g in list(test.groupby(["horizon", "asset"])) + [(("all", "all"), test)]:
        k, n = int(g.ok.sum()), len(g)
        lo, hi = wilson(k, n)
        rows.append({"horizon": h, "asset": a, "n": n, "sender_known": g.p_asset.notna().mean(),
                     "series_ok": g.ok_series.mean(), "start_ok_round": g.ok_start_round.mean(),
                     "start_ok": g.ok_start.mean(), "burst_share": g.burst.mean(),
                     "all_ok_outside_bursts": g.ok[~g.burst].mean(),
                     "all_ok": k / n, "all_ok_lo": lo, "all_ok_hi": hi})
    acc = pd.DataFrame(rows)
    acc.to_csv(f"{RESULTS}/creation_accuracy.csv", index=False)
    print(acc.to_string())
    conf = pd.crosstab(test.horizon + "/" + test.asset, test.p_horizon.fillna("?") + "/" + test.p_asset.fillna("?"))
    conf.to_csv(f"{RESULTS}/creation_confusion.csv")
    miss = test[~test.ok_start | ~test.ok_start_round][["condition_id", "asset", "horizon", "start", "p_start",
                                                         "p_start_seq", "burst", "ts", "lead", "sender"]]
    miss.to_csv(f"{RESULTS}/creation_start_errors.csv", index=False)
    print(f"start misses: {len(miss)}")
    print(miss.head(20).to_string())


    # STEP 5: batching — does anything besides the sender
    # carry the series? (bundle size, bundler EOA, order)
    # ===================================================
    d = d.sort_values(["start", "block", "tx_index", "log_index"])
    d["rank"] = d.groupby("start").cumcount()
    d["slot_n"] = d.groupby("start").condition_id.transform("size")
    d["series"] = d.asset + "/" + d.horizon
    rows = [{"stat": "userops_per_tx", "value": k, "share": v}
            for k, v in d.ops_in_tx.value_counts(normalize=True).sort_index().items()]
    rows += [{"stat": "markets_per_slot", "value": k, "share": v}
             for k, v in d.drop_duplicates("start").slot_n.value_counts(normalize=True).sort_index().items()]
    if "bundler" in d and d.bundler.notna().any():
        b = d[d.bundler.notna()]
        purity = b.groupby("bundler").series.agg(lambda x: x.value_counts(normalize=True).iloc[0])
        rows += [{"stat": "bundler_count", "value": b.bundler.nunique(), "share": np.nan},
                 {"stat": "bundler_series_purity_mean", "value": np.nan, "share": purity.mean()}]
    for n in (7, 14, 21):
        g = d[d.slot_n == n]
        top = g.groupby("series")["rank"].agg(lambda x: x.value_counts(normalize=True).iloc[0])
        rows.append({"stat": f"rank_modal_share_slot{n}", "value": n, "share": top.mean()})
    bat = pd.DataFrame(rows)
    bat.to_csv(f"{RESULTS}/creation_batching.csv", index=False)
    print(bat.to_string())


    # STEP 6: after the fact — end from the resolution time
    # (delay = TRAIN median) and horizon from the span
    # =====================================================
    d = d[d.resolved_epoch.notna()].copy()
    d["delay"] = d.resolved_epoch - (d.start + d.horizon.map(HORIZON_S))
    delay = float(d[d.period == "train"].delay.median())
    d["span"] = d.resolved_epoch - d.ts
    hs = np.array(list(HORIZON_S.values()))
    names = np.array(list(HORIZON_S))
    d["p_horizon_span"] = names[np.abs(d.span.values[:, None] - (LEAD + hs[None, :] + delay)).argmin(axis=1)]
    Hs = d.horizon.map(HORIZON_S)
    d["p_end"] = np.round((d.resolved_epoch - delay) / Hs) * Hs
    rows = []
    for (per, h), g in d.groupby(["period", "horizon"]):
        rows.append({"period": per, "horizon": h, "n": len(g), "delay_median": g.delay.median(),
                     "delay_p99": g.delay.quantile(0.99), "delay_max": g.delay.max(),
                     "end_ok": (g.p_end == g.start + g.horizon.map(HORIZON_S)).mean(),
                     "horizon_from_span_ok": (g.p_horizon_span == g.horizon).mean()})


    # STEP 7: the pilot day's fetched reports — is the
    # reporting account the creating account?
    # ================================================
    path = f"{CACHE}/resolution.jsonl"
    if os.path.exists(path):
        rep = {}
        with open(path) as f:
            for line in f:
                last = {}
                for l in sorted(json.loads(line)["logs"], key=lambda l: (int(l["blockNumber"], 16), int(l["logIndex"], 16))):
                    if l["topics"][0] == TOPIC_REPORT:
                        last[l["transactionHash"]] = "0x" + l["topics"][1][-40:].lower()
                    elif l["transactionHash"] in last:
                        rep["0x" + l["topics"][1][2:].lower()] = last[l["transactionHash"]]
        p = d[d.condition_id.isin(rep)]
        same = (p.condition_id.map(rep) == p.sender).mean() if len(p) else np.nan
        rows.append({"period": "pilot", "horizon": "all", "n": len(p), "reporter_is_creator": same})
        print(f"pilot day: {len(p)} resolutions with a fetched report, reporter == creator: {same:.4%}")
    rr = pd.DataFrame(rows)
    rr.to_csv(f"{RESULTS}/resolution_rule.csv", index=False)
    print(rr.to_string())








if __name__ == "__main__":
    main()
