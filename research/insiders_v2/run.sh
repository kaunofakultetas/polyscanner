#!/bin/bash
############################################################
#  [*] run.sh — run one insiders_v2 script in a throwaway
#  polyscanner-research container (the brief's template,
#  OpenMP / BLAS pools capped at the 2-thread budget),
#  logging to cache/logs/<script>[_<arg>].log
#
#    research/insiders_v2/run.sh 02_tape.py v1
#    research/insiders_v2/run.sh all   — every step in order
#
#  Order (disk cap ~15 GB: the 5.5 GB V1 tape is pruned
#  once everything that needs it has run):
#    01 markets → 02 tape v1 → 04 wallets v1 (V1 ledger
#    observations + the V1 residue tape) → 05 probes v1 →
#    06 cap_v1 (capacity of every design bet) → prune
#    tape_v1 → 02 tape v2 → 03 fees → 04 wallets v2 → 05
#    probes v2 → 06 design → 07 test (ONCE) → 08 cases →
#    09 test breakdown.
#  02 is the one heavy pass per era over the shared tape;
#  everything after it reads this study's cache.
#  Replace this file with `mv`, never edit it in place while
#  a run is going (bash reads scripts incrementally).
############################################################

set -eo pipefail
cd "$(dirname "$0")/../.."
mkdir -p research/insiders_v2/cache/logs

run_one() {
    tag="$(basename "$1" .py)${2:+_$2}"
    name="ins-$(echo "$tag" | tr '_' '-')"
    sudo -n docker run --rm --name "$name" --user 1000:1000 -e HOME=/tmp \
        -e OMP_NUM_THREADS=2 -e OPENBLAS_NUM_THREADS=2 -e MKL_NUM_THREADS=2 \
        -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
        -w /research/insiders_v2 polyscanner-research python3 -u "/research/insiders_v2/$1" $2 \
        2>&1 | tee "research/insiders_v2/cache/logs/$tag.log"
}

if [ "$1" = "all" ]; then
    run_one 01_markets.py
    run_one 02_tape.py v1
    run_one 04_wallets.py v1
    run_one 05_probes.py v1
    run_one 06_design.py cap_v1
    rm -rf research/insiders_v2/cache/tape_v1
    run_one 02_tape.py v2
    run_one 03_fees.py
    run_one 04_wallets.py v2
    run_one 05_probes.py v2
    run_one 06_design.py
    run_one 07_test.py
    run_one 08_cases.py
    run_one 09_test_breakdown.py
else
    run_one "$1" "$2"
fi
