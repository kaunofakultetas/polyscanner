#!/bin/bash
############################################################
#  [*] run.sh — run one makers_v2 script in a throwaway
#  polyscanner-research container (the brief's template,
#  OpenMP / BLAS pools capped at the 2-thread budget),
#  logging to cache/logs/<script>[_<arg>].log
#
#    research/makers_v2/run.sh 03_tape.py v1
#    research/makers_v2/run.sh all   — every design step
#
#  Order (disk cap ~12 GB: the V1 tape is deleted as soon
#  as its engine pass has run):
#    01 markets → 02 wallets → 03 tape v1 → 05 engine v1 →
#    rm tape_v1 → 03 tape v2 → 04 fees → 05 engine v2 → 06
#    tiers → 07 q1 → 08 q2 → 09 q3 design. The test (10) is
#    NOT part of `all`: it runs once, by hand, with
#    MAKERS_TOUCH_TEST=1 (see its header; MAKERS_TEST_REUSE=1
#    re-evaluates without rerunning its engine). 11 (the
#    post-test audit) reads tape_v2 and the test tiers — run
#    03_tape.py v2 again if the tape was deleted.
#  MAKERS_TOUCH_TEST / MAKERS_FRESH / MAKERS_OUT_TAG /
#  MAKERS_TEST_REUSE are passed through to the container.
#  Replace this file with `mv`, never edit it in place while
#  a run is going (bash reads scripts incrementally).
############################################################

set -eo pipefail
cd "$(dirname "$0")/../.."
mkdir -p research/makers_v2/cache/logs

run_one() {
    tag="$(basename "$1" .py)${2:+_$2}${MAKERS_OUT_TAG}"
    name="mk-$(echo "$tag" | tr '_' '-')"
    sudo -n docker run --rm --name "$name" --user 1000:1000 -e HOME=/tmp \
        -e OMP_NUM_THREADS=2 -e OPENBLAS_NUM_THREADS=2 -e MKL_NUM_THREADS=2 \
        ${MAKERS_TOUCH_TEST:+-e MAKERS_TOUCH_TEST=$MAKERS_TOUCH_TEST} \
        ${MAKERS_FRESH:+-e MAKERS_FRESH=$MAKERS_FRESH} ${MAKERS_OUT_TAG:+-e MAKERS_OUT_TAG=$MAKERS_OUT_TAG} \
        ${MAKERS_TEST_REUSE:+-e MAKERS_TEST_REUSE=$MAKERS_TEST_REUSE} \
        -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
        -w /research/makers_v2 polyscanner-research python3 -u "/research/makers_v2/$1" $2 \
        2>&1 | tee "research/makers_v2/cache/logs/$tag.log"
}

if [ "$1" = "all" ]; then
    run_one 01_markets.py
    run_one 02_wallets.py
    run_one 03_tape.py v1
    run_one 05_engine.py v1
    rm -rf research/makers_v2/cache/tape_v1
    run_one 03_tape.py v2
    run_one 04_fees.py
    run_one 05_engine.py v2
    run_one 06_tiers.py
    run_one 07_q1.py
    run_one 08_q2.py
    run_one 09_q3_design.py
else
    run_one "$1" "$2"
fi
