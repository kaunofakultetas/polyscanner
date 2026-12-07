############################################################
#  [*] 08_fetch_resolution — resolution reports from chain
#
#  For every target of a target file (block ranges holding
#  resolutions of the crypto resolver) fetches, in ONE
#  eth_getLogs over [from_block, to_block]:
#
#    - the resolver's own report event (0xc50439cd…):
#      topic1 = the reporting smart account, data = (a
#      32-byte report id — NOT the questionId —, payouts[])
#    - CTF ConditionResolution: conditionId / oracle /
#      questionId in the topics, the payout vector in data
#
#  and keeps the reports plus the CTF resolutions whose
#  oracle is the crypto resolver (the report and its CTF
#  resolution sit next to each other in one transaction).
#  One JSON record per target on stdout. Runs in the django
#  container (see rpc_common):
#
#    sudo -n docker exec -i polyscanner-django python3 \
#      /research/updown_identify/08_fetch_resolution.py \
#      <targets.csv> <out.jsonl> [limit] \
#      >> research/updown_identify/cache/<out.jsonl>
#
#  Resumable: targets already in <out.jsonl> are skipped.
#  Cost: 1 request per target.
############################################################


import csv
import sys

sys.path.insert(0, "/research/updown_identify")
from rpc_common import CACHE, CRYPTO_ORACLE, CTF, ORACLE_TOPIC, TOPIC_ORACLE_REPORT, done_keys, emit, paced_call  # noqa: E402

# ConditionResolution(bytes32 indexed conditionId, address indexed oracle,
#                     bytes32 indexed questionId, uint256 outcomeSlotCount, uint256[] payoutNumerators)
TOPIC_RESOLUTION = "0xb44d84d3289691f71497564b85d4233648d9dbae8cbdbb4329f301c3a0185894"

LOG_FIELDS = ("blockNumber", "blockTimestamp", "transactionHash", "transactionIndex", "logIndex", "topics", "data")








############################################################
# fetch_target
############################################################
#
# One target → its record (possibly with empty lists).
#
# Used by:
#   - main (below)
############################################################

def fetch_target(key, a, b):
    logs = paced_call("eth_getLogs", [{"address": [CRYPTO_ORACLE, CTF],
                                       "topics": [[TOPIC_ORACLE_REPORT, TOPIC_RESOLUTION]],
                                       "fromBlock": hex(a), "toBlock": hex(b)}])
    keep = []
    for l in logs:
        address, topic0 = l["address"].lower(), l["topics"][0].lower()
        if address == CRYPTO_ORACLE and topic0 == TOPIC_ORACLE_REPORT:
            keep.append(l)
        elif address == CTF and topic0 == TOPIC_RESOLUTION and l["topics"][2].lower() == ORACLE_TOPIC:
            keep.append(l)
    return {"key": key, "a": a, "b": b, "logs": [{k: l.get(k) for k in LOG_FIELDS} for l in keep]}








############################################################
# main
############################################################
#
# argv: targets csv and output jsonl (under cache/), an
# optional limit on the number of missing targets.
#
# Used by:
#   - run_all.sh (the pilot day, then the resolution days)
############################################################

def main():
    targets, out = f"{CACHE}/{sys.argv[1]}", f"{CACHE}/{sys.argv[2]}"
    limit = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] != "all" else None
    done = done_keys(out)
    with open(targets) as f:
        todo = [r for r in csv.DictReader(f) if r["key"] not in done]
    if limit is not None:
        todo = todo[:limit]
    print(f"targets to fetch: {len(todo)} ({len(done)} cached)", file=sys.stderr)

    for n, r in enumerate(todo, 1):
        emit(fetch_target(r["key"], int(r["from_block"]), int(r["to_block"])))
        if n % 200 == 0:
            print(f"  {n}/{len(todo)}", file=sys.stderr, flush=True)








if __name__ == "__main__":
    main()
