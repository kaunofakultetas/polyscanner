############################################################
#  [*] 06_fetch_anchors — block → timestamp anchors
#
#  Polygon's block time is not constant (2.0 s in April
#  2026, ~1.5 s by September), and the catalog has no block
#  times for markets discovery has not reached yet. This
#  fetches the timestamp of every STEP-th block from FIRST
#  to the chain head (eth_getBlockByNumber in paced batches
#  of rpc_common.BATCH — drpc's free tier answers HTTP 500 to
#  a batch of 50) and prints one JSON record per block:
#
#    {"key": block, "block": block, "ts": unix seconds}
#
#  07_targets_chain.py interpolates creation times → blocks
#  from them. Runs in the django container (see rpc_common):
#
#    sudo -n docker exec -i polyscanner-django python3 \
#      /research/updown_identify/06_fetch_anchors.py \
#      >> research/updown_identify/cache/anchors.jsonl
############################################################


import sys

sys.path.insert(0, "/research/updown_identify")
from rpc_common import BATCH, CACHE, _PACER, done_keys, emit, paced_batch, rpc  # noqa: E402

FIRST = 85_000_000
STEP = 20_000
OUT = f"{CACHE}/anchors.jsonl"








############################################################
# main
############################################################
#
# Used by:
#   - run_all.sh
############################################################

def main():
    done = done_keys(OUT)
    _PACER.wait()
    head = rpc().head()
    todo = [b for b in range(FIRST, head, STEP) if b not in done] + [head]
    print(f"anchors to fetch: {len(todo)}", file=sys.stderr)
    for i in range(0, len(todo), BATCH):
        chunk = todo[i:i + BATCH]
        blocks = paced_batch("eth_getBlockByNumber", [[hex(b), False] for b in chunk])
        for b, blk in zip(chunk, blocks):
            emit({"key": b, "block": b, "ts": int(blk["timestamp"], 16)})








if __name__ == "__main__":
    main()
