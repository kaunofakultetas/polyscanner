############################################################
#  [*] 04_creation_features — one row per market creation
#
#  Decodes the JSONL records of 03_fetch_creation.py into
#  one row per ConditionPreparation of the crypto resolver:
#
#    block, ts (block timestamp), tx, tx_index, log_index,
#    condition_id, question_id,
#    sender   — the smart account whose userOp prepared it
#               (topic2 of the first UserOperationEvent after
#               the preparation in the same transaction)
#    nonce_key / nonce_seq — that userOp's 4337 nonce
#    ops_in_tx, op_rank — bundle size and position
#    bundler, pvg, max_fee, ... — only for `full` records
#
#  joined with the truth table (asset, horizon, start, end)
#  where the market is a catalog one. Writes
#  cache/creation_<name>.parquet for each input file:
#
#    creation.jsonl       → creation_catalog.parquet
#    creation_chain.jsonl → creation_chain.parquet
#
#  (a missing input is skipped).
############################################################


import json
import os
import sys

import pandas as pd

sys.path.insert(0, "/research/updown_identify")
from decode_common import decode_handle_ops  # noqa: E402

CACHE = "/research/updown_identify/cache"

INPUTS = {"creation.jsonl": "creation_catalog.parquet", "creation_chain.jsonl": "creation_chain.parquet"}








############################################################
# decode_record
############################################################
#
# One fetch record → its preparation rows. Every log of a
# transaction is ordered by logIndex: the userOp that
# executed a preparation emits its UserOperationEvent right
# after its own inner calls, so the first userOp event with
# a larger logIndex in the same transaction is the one.
#
# Used by:
#   - main (below)
############################################################

def decode_record(r):
    rows = []
    uops = {}
    for u in r["uops"]:
        uops.setdefault(u["transactionHash"], []).append(u)
    for lst in uops.values():
        lst.sort(key=lambda u: int(u["logIndex"], 16))
    decoded = {h: decode_handle_ops(t["input"]) for h, t in r.get("txs", {}).items()}

    for l in r["logs"]:
        h = l["transactionHash"]
        li = int(l["logIndex"], 16)
        tx_uops = uops.get(h, [])
        mine = next((u for u in tx_uops if int(u["logIndex"], 16) > li), None)
        nonce = int(mine["data"][2:66], 16) if mine else None
        row = {
            "key": r["key"],
            "block": int(l["blockNumber"], 16),
            "ts": int(l["blockTimestamp"], 16) if l.get("blockTimestamp") else None,
            "tx": h,
            "tx_index": int(l["transactionIndex"], 16),
            "log_index": li,
            "condition_id": "0x" + l["topics"][1][2:].lower(),
            "question_id": "0x" + l["topics"][3][2:].lower(),
            "sender": ("0x" + mine["topics"][2][-40:].lower()) if mine else None,
            "nonce_key": format(nonce >> 64, "048x") if nonce is not None else None,
            "nonce_seq": (nonce & ((1 << 64) - 1)) if nonce is not None else None,
            "uop_success": int(mine["data"][66:130], 16) if mine else None,
            "ops_in_tx": len(tx_uops),
            "op_rank": tx_uops.index(mine) if mine else None,
        }


        # STEP 1: the full-mode extras (bundler, gas fields)
        # ==================================================
        ops = decoded.get(h)
        if ops is not None:
            tx = r["txs"][h]
            op = next((o for o in ops if o["question_id"] == row["question_id"]), {})
            row.update(bundler=tx["from"].lower(), bundler_nonce=int(tx["nonce"], 16),
                       tx_max_fee=int(tx["maxFeePerGas"], 16) if tx.get("maxFeePerGas") else None,
                       pvg=op.get("pvg"), call_gas=op.get("call_gas"), verif_gas=op.get("verif_gas"),
                       op_max_fee=op.get("max_fee"), op_max_priority=op.get("max_priority"),
                       paymaster=op.get("paymaster"), op_sender=op.get("sender"))
        rows.append(row)
    return rows








############################################################
# main
############################################################
#
# Used by:
#   - run_all.sh
############################################################

def main():
    truth = pd.read_parquet(f"{CACHE}/truth.parquet")[["condition_id", "asset", "horizon", "start", "end",
                                                       "winning_index", "resolved_block", "resolved_epoch"]]
    for name, out in INPUTS.items():
        path = f"{CACHE}/{name}"
        if not os.path.exists(path):
            continue
        rows = []
        with open(path) as f:
            for line in f:
                try:
                    rows.extend(decode_record(json.loads(line)))
                except ValueError:
                    continue
        d = pd.DataFrame(rows).drop_duplicates("condition_id")
        d = d.merge(truth, on="condition_id", how="left")
        d.to_parquet(f"{CACHE}/{out}", index=False)
        print(f"{name}: {len(d):,} preparations, {d.sender.isna().sum()} without a userOp sender, "
              f"{d.asset.notna().sum():,} with truth, {d.sender.nunique()} senders")








if __name__ == "__main__":
    main()
