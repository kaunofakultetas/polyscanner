#!/bin/sh
############################################################
#  [*] run_all — the crypto_updown study end to end
#
#  Every step runs in a throwaway polyscanner-research
#  container (2 DuckDB threads / 8GB inside the scripts).
#  Run from the repository root with docker via sudo:
#
#    sh research/crypto_updown/run_all.sh
#
#  Step 2 downloads public Binance klines (default network);
#  steps 3 and 9 each scan the tape once (~30-60 min on a
#  busy host); every step caches and skips finished work,
#  so a rerun resumes. Results land in results/*.csv, the
#  narrative in FINDINGS.md.
############################################################

set -e
cd "$(dirname "$0")/../.."

run() {
    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
        -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
        polyscanner-research python3 "/research/crypto_updown/$1"
}

run 01_markets.py      # market → (asset, horizon, window) map
run 02_binance.py      # Binance 1m / 1s klines
run 03_tape.py         # the fills of the mapped markets
run 04_validate.py     # Binance vs resolutions, reference noise
run 05_panel.py        # per-second aggregates + checkpoint panel
run 06_fairvalue.py    # Q1 market vs fair value
run 07_latency.py      # Q2 catch-up speed, stale fills
run 08_biases.py       # Q3 open bias, time of day, momentum
run 09_wallets.py      # Q4 who trades, who profits
run 10_rules.py        # Q5 train scan → one test run
run 11_fees.py         # taker-fee forensics
