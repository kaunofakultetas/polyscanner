#!/bin/sh
############################################################
#  [*] run.sh — the skill study, end to end
#
#  Runs each step in its own throwaway polyscanner-research
#  container (2 CPUs / 12 GB cap; DuckDB itself is capped at
#  2 threads / 8 GB by skill_common.study_connect), in
#  order, stopping at the first failure. Logs go to
#  cache/log_<step>.txt, written by the calling user — run
#  the script as yourself and let DOCKER carry the sudo.
#  From the repo root:
#
#    DOCKER="sudo -n docker" sh research/skill/run.sh
#    DOCKER="sudo -n docker" sh research/skill/run.sh 06b_walkforward 07_mm
#
#  Steps 01–03 and 06a are the heavy tape / cache builds
#  (~4 h together on a shared 8-core host); the rest read
#  the caches. 02 and 06a are resumable (finished chunks /
#  window files are skipped).
############################################################

STEPS=${*:-"01_markets 02_wallet_month 03_wm 04_distribution 05_luck 06a_windows 06b_walkforward 07_mm 08_category 09_export 10_report"}
DOCKER=${DOCKER:-docker}
ROOT=$(pwd)

for s in $STEPS; do
    echo "=== $s $(date -u +%FT%TZ)"
    $DOCKER run --rm --name "skill-$s" --cpus 2 --memory 12g --user 1000:1000 -e HOME=/tmp \
        -v "$ROOT/_DOWNLOAD:/download:ro" -v "$ROOT/research:/research" \
        polyscanner-research python3 -u "/research/skill/$s.py" > "$ROOT/research/skill/cache/log_$s.txt" 2>&1 \
        || { echo "FAILED $s (see research/skill/cache/log_$s.txt)"; exit 1; }
done
echo "=== done $(date -u +%FT%TZ)"
