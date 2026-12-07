#!/bin/bash
############################################################
#  [*] run.sh — run one flows_v2 script in a throwaway
#  polyscanner-research container (the brief's template at
#  --cpus 2 / --memory 10g, OpenMP / BLAS pools capped at
#  the 2-thread budget, no bytecode written into other
#  studies' folders), logging to cache/logs/<script>.log
#
#    research/flows_v2/run.sh 02_flows.py
#    research/flows_v2/run.sh design  — 05, then 02 → 04, 06
#
#  05_units.py needs no flow (V1 + V2 trade tapes only) and
#  writes the per-wallet design totals 03 and 04 read, so it
#  runs first.
#
#  01_fetch.py is NOT run from here: the fetch is one long
#  container of its own (polyscanner-research-flows) that
#  shares the RPC provider with the production live tail.
#  07_test.py runs ONCE, by hand, with FLOWS_TOUCH_TEST=1
#  (its header holds the pre-registration); FLOWS_DRYRUN=1
#  with FLOWS_RESULTS=<scratch folder> runs its code on the
#  design window instead (a code check).
#  Replace this file with `mv`, never edit it in place while
#  a run is going (bash reads scripts incrementally).
############################################################

set -eo pipefail
cd "$(dirname "$0")/../.."
mkdir -p research/flows_v2/cache/logs

run_one() {
    tag="$(basename "$1" .py)${2:+_$2}"
    name="flows-$(echo "$tag" | tr '_' '-')"
    sudo -n docker run --rm --name "$name" --user 1000:1000 -e HOME=/tmp --cpus 2 --memory 10g \
        -e OMP_NUM_THREADS=2 -e OPENBLAS_NUM_THREADS=2 -e MKL_NUM_THREADS=2 -e PYTHONDONTWRITEBYTECODE=1 \
        ${FLOWS_TOUCH_TEST:+-e FLOWS_TOUCH_TEST=$FLOWS_TOUCH_TEST} ${FLOWS_DRYRUN:+-e FLOWS_DRYRUN=$FLOWS_DRYRUN} \
        ${FLOWS_RESULTS:+-e FLOWS_RESULTS=$FLOWS_RESULTS} \
        -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
        -w /research/flows_v2 polyscanner-research python3 -u "/research/flows_v2/$1" $2 \
        2>&1 | tee "research/flows_v2/cache/logs/$tag.log"
}

if [ "$1" = "design" ]; then
    run_one 05_units.py
    run_one 02_flows.py
    run_one 03_describe.py
    run_one 04_entities.py
    run_one 06_design.py
else
    run_one "$1" "$2"
fi
