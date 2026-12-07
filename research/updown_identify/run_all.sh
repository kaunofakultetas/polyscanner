#!/bin/sh
############################################################
#  [*] run_all — the updown_identify study end to end
#
#  Which asset and window is a chain-only crypto "Up or
#  Down" market? Run from the repository root (docker via
#  sudo):
#
#    sh research/updown_identify/run_all.sh
#
#  Three kinds of steps:
#
#    db   — read-only psql inside polyscanner-postgres
#    rpc  — python inside polyscanner-django (the only
#           container with RPC egress; /research is mounted
#           read-only there, so fetchers print JSONL that is
#           appended to the cache), paced ≤ 2 requests/s
#    ana  — throwaway polyscanner-research containers
#
#  Every fetch resumes from its cache (≈ 7.0k + 0.5k + 2.4k
#  requests, ~2.5 h at the free tier's pace); the analysis
#  steps are deterministic. Results land in results/*.csv.
############################################################

set -e
cd "$(dirname "$0")/../.."

C=research/updown_identify/cache

ana() {
    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp -e OMP_NUM_THREADS=2 \
        -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
        polyscanner-research python3 -u "/research/updown_identify/$1"
}

rpc() {
    out=$1; shift
    sudo -n docker exec -i polyscanner-django python3 "/research/updown_identify/$@" \
        >> "$C/$out" 2>> "$C/fetch.log"
}

sh research/updown_identify/01_truth.sh                                     # db: truth + chain markets
ana 02_targets.py                                                           # truth table, fetch targets
rpc creation.jsonl 03_fetch_creation.py targets_creation.csv creation.jsonl 286 full   # pilot day, full txs
rpc creation.jsonl 03_fetch_creation.py targets_creation.csv creation.jsonl all        # the overlap
rpc resolution.jsonl 08_fetch_resolution.py targets_resolution.csv resolution.jsonl all # pilot reports
ana 04_creation_features.py                                                 # one row per preparation
ana 05_creation_rule.py                                                     # registry + lead, TRAIN → TEST
rpc anchors.jsonl 06_fetch_anchors.py                                       # block → time anchors
ana 07_targets_chain.py                                                     # census + resolution days
rpc creation_chain.jsonl 03_fetch_creation.py targets_chain.csv creation_chain.jsonl all
rpc resolution_chain.jsonl 08_fetch_resolution.py targets_resolution_chain.csv resolution_chain.jsonl all
rpc resolution_4h.jsonl 08_fetch_resolution.py targets_resolution_4h.csv resolution_4h.jsonl all
ana 04_creation_features.py                                                 # (again, for the census)
ana 09_binance.py                                                           # 1m / 1s reference klines
ana 10_fills.py                                                             # maker fills of the truth markets
ana 11_outcome_match.py                                                     # asset from resolved outcomes
ana 12_comovement.py                                                        # asset from the price path
ana 13_census.py                                                            # accounts after the catalog
ana 14_validate_identify.py                                                 # identify.py on held-out truth
ana 15_time_to_identify.py                                                  # summary: when is a market known
ana 16_burst_tiebreak.py                                                    # flagged starts, settled live
