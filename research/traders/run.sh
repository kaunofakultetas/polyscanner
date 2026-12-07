#!/bin/bash
############################################################
#  [*] run.sh — run one traders-study script in a throwaway
#  polyscanner-research container (the brief's template,
#  with the OpenMP / BLAS pools capped at the 2-thread
#  budget), logging to cache/logs/<script>.log
#
#    research/traders/run.sh 01_build_tape.py
#    research/traders/run.sh all      — every step in order
#
#  01 → 02 build and consume the scratch int tape (02
#  deletes it bucket by bucket); 05 is the one heavy pass
#  over trades_v for all market-level work; the rest read
#  the small caches. Replace this file with `mv`, never edit
#  it in place while a run is going (bash reads scripts
#  incrementally).
############################################################

set -eo pipefail
cd "$(dirname "$0")/../.."
mkdir -p research/traders/cache/logs

run_one() {
    name="traders-$(basename "$1" .py | tr '_' '-')"
    sudo -n docker run --rm --name "$name" --user 1000:1000 -e HOME=/tmp \
        -e OMP_NUM_THREADS=2 -e OPENBLAS_NUM_THREADS=2 -e MKL_NUM_THREADS=2 \
        -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
        -w /research/traders polyscanner-research python3 -u "/research/traders/$1" \
        2>&1 | tee "research/traders/cache/logs/$(basename "$1" .py).log"
}

if [ "$1" = "all" ]; then
    for s in 01_build_tape.py 02_wallet_tables.py 03_wallet_features.py 04_segments.py 05_market_pass.py \
             06_markouts.py 07_counterparty.py 08_insiders.py 09_lifecycle.py 10_production_rules.py; do
        run_one "$s"
    done
else
    run_one "$1"
fi
