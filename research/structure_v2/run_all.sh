#!/bin/sh
############################################################
#  [*] run_all — the structure_v2 study end to end
#
#  Every step runs in a throwaway polyscanner-research
#  container (DuckDB capped at 2 threads / 8 GB inside the
#  scripts, numpy single-threaded). Run from anywhere with
#  docker via sudo:
#
#    sh research/structure_v2/run_all.sh
#
#  The V2 steps need the complete V2 export
#  (research/common/cache/v2/, common/export_v2.py). Steps
#  02, 05 and 10 scan a tape once each (10-30 min apiece on
#  a busy host); 06 and 08 walk every set / family (~1 h
#  each for V1). Finished buckets are skipped on rerun.
#  13_test.py is the ONE pre-registered test and only runs
#  with STRUCT_TOUCH_TEST=1 (not set here).
############################################################

set -e
cd "$(dirname "$0")/../.."

run() {
    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp -e OMP_NUM_THREADS=1 $ENV \
        -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
        polyscanner-research python3 "/research/structure_v2/$@"
}

# the engines run as two single-thread shards (even / odd
# buckets) — the study's 2-core budget
shards() {
    ENV="-e STRUCT_BUCKETS=$(seq -s, 0 2 30) $1" run $2 & ENV="-e STRUCT_BUCKETS=$(seq -s, 1 2 31) $1" run $2; wait
}

run 01_markets.py               # market dictionary, neg-risk set keys
run 02_tape.py v1               # compact maker tape, V1
run 02_tape.py v2               # compact maker tape, V2 (+ block map)
run 03_fees.py                  # the V2 taker fee schedule (design window)
run 04_families.py              # nested ladders from question text
run 05_group_tape.py v1         # tape re-bucketed by set / family
run 05_group_tape.py v2
shards "" "06_sets.py v1 all"            # Q1 engine
shards "" "06_sets.py v2 design"
shards "-e STRUCT_FRESH=10" "06_sets.py v2 design"   # F = 10 s sensitivity
shards "" "08_ladders.py v1 all"         # Q2 engine
shards "" "08_ladders.py v2 design"
run 07_sets_report.py           # Q1 tables
run 09_ladders_report.py        # Q2 tables
run 10_early_tape.py v1         # Q3 anchor snapshots
run 10_early_tape.py v2
run 11_early.py                 # Q3 calibration + rule scan
run 12_arbitrageurs.py v1 v2    # Q1 who trades sets
# the ONE pre-registered test (already run; rerunning reproduces it),
# then the post-hoc checks of its trades:
# ENV="-e STRUCT_TOUCH_TEST=1" run 13_test.py
# ENV="-e STRUCT_TOUCH_TEST=1" run 14_test_robustness.py
