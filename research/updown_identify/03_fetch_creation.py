############################################################
#  [*] 03_fetch_creation — creation transactions from chain
#
#  For every target of a target file (block ranges holding
#  preparations of the crypto resolver) fetches, in ONE
#  eth_getLogs over [from_block, to_block]:
#
#    - every CTF ConditionPreparation (all oracles — the
#      crypto resolver's are picked out by topic2 later)
#    - every EntryPoint UserOperationEvent: topic2 is the
#      smart account (sender) that executed the userOp, the
#      data carries the nonce (192-bit key ‖ sequence)
#
#  and keeps the preparations of the crypto resolver plus
#  the userOp events of the same transactions (the op that
#  prepared a condition is the first UserOperationEvent after
#  it in its transaction). With `full` it also fetches each
#  preparing transaction (bundler EOA, gas, handleOps
#  calldata) — used for the pilot day only.
#
#  One JSON record per target on stdout (key = target key).
#  Runs in the django container (see rpc_common):
#
#    sudo -n docker exec -i polyscanner-django python3 \
#      /research/updown_identify/03_fetch_creation.py \
#      <targets.csv> <out.jsonl> [limit] [full] \
#      >> research/updown_identify/cache/<out.jsonl>
#
#  Resumable: targets already in <out.jsonl> are skipped.
#  Cost: 1 request per target (+ ⌈txs/10⌉ with full).
############################################################


import csv
import sys

sys.path.insert(0, "/research/updown_identify")
from rpc_common import (CACHE, CTF, ENTRY_POINT, ORACLE_TOPIC, TOPIC_PREP, TOPIC_USER_OP,  # noqa: E402
                        done_keys, emit, paced_batch, paced_call)

# log fields worth keeping (the rest is provider noise)
LOG_FIELDS = ("blockNumber", "blockTimestamp", "transactionHash", "transactionIndex", "logIndex", "topics", "data")
TX_FIELDS = ("from", "nonce", "transactionIndex", "input", "gasPrice", "maxFeePerGas", "maxPriorityFeePerGas", "gas")








############################################################
# fetch_target
############################################################
#
# One target → its record. A range without a preparation of
# the crypto resolver is recorded anyway, with empty lists,
# so it is not refetched.
#
# Used by:
#   - main (below)
############################################################

def fetch_target(key, a, b, full):
    # STEP 1: preparations and userOp events in one request
    # =====================================================
    logs = paced_call("eth_getLogs", [{"address": [CTF, ENTRY_POINT], "topics": [[TOPIC_PREP, TOPIC_USER_OP]],
                                       "fromBlock": hex(a), "toBlock": hex(b)}])
    preps = [l for l in logs if l["address"].lower() == CTF and l["topics"][0] == TOPIC_PREP
             and len(l["topics"]) > 2 and l["topics"][2].lower() == ORACLE_TOPIC]
    hashes = sorted({l["transactionHash"] for l in preps})
    wanted = set(hashes)
    uops = [l for l in logs if l["address"].lower() == ENTRY_POINT and l["transactionHash"] in wanted]
    record = {"key": key, "a": a, "b": b,
              "logs": [{k: l.get(k) for k in LOG_FIELDS} for l in preps],
              "uops": [{k: l.get(k) for k in LOG_FIELDS} for l in uops], "txs": {}}


    # STEP 2: optionally the preparing transactions themselves
    # ========================================================
    if full and hashes:
        txs = paced_batch("eth_getTransactionByHash", [[h] for h in hashes])
        record["txs"] = {h: {k: t.get(k) for k in TX_FIELDS} for h, t in zip(hashes, txs)}
    return record








############################################################
# main
############################################################
#
# argv: targets csv (key, from_block, to_block) and output
# jsonl (both under cache/), an optional limit on the number
# of missing targets fetched this run, and `full`.
#
# Used by:
#   - run_all.sh (the catalog targets, then the census)
############################################################

def main():
    targets, out = f"{CACHE}/{sys.argv[1]}", f"{CACHE}/{sys.argv[2]}"
    limit = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] != "all" else None
    full = "full" in sys.argv[4:]
    done = done_keys(out)
    with open(targets) as f:
        todo = [r for r in csv.DictReader(f) if r["key"] not in done]
    if limit is not None:
        todo = todo[:limit]
    print(f"targets to fetch: {len(todo)} ({len(done)} cached)", file=sys.stderr)

    for n, r in enumerate(todo, 1):
        emit(fetch_target(r["key"], int(r["from_block"]), int(r["to_block"]), full))
        if n % 200 == 0:
            print(f"  {n}/{len(todo)}", file=sys.stderr, flush=True)








if __name__ == "__main__":
    main()
