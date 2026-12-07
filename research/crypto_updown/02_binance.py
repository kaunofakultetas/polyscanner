############################################################
#  [*] 02_binance — reference price data from Binance
#
#  Downloads monthly kline zips from data.binance.vision
#  (public bulk data; the container runs on the default
#  network), verifies each against its .CHECKSUM (sha256),
#  and converts it to cache/binance/<interval>/<SYMBOL>-
#  <YYYY-MM>.parquet (t = open second, o/h/l/c/v). The zip
#  is deleted after conversion; a month whose parquet
#  already exists is skipped, so reruns resume.
#
#    1m — every asset, 2025-02 → 2026-04 (hourly / daily /
#         4h windows, and trailing realized volatility)
#    1s — the 5m/15m era per asset (first 15m market month
#         → 2026-04); ~55MB zip / ~30MB parquet per month
#
#  Timestamp units: SPOT files switched to MICROseconds on
#  2025-01-01, USD-M futures files are in milliseconds, and
#  futures CSVs carry a header row while spot CSVs do not.
############################################################


import hashlib
import io
import os
import sys
import time
import urllib.request
import zipfile

import pandas as pd

sys.path.insert(0, "/research/crypto_updown")
from updown_common import BINANCE, SYMBOLS, kline_path  # noqa: E402

BASE = "https://data.binance.vision/data"

MONTHS_1M = [str(p) for p in pd.period_range("2025-02", "2026-04", freq="M")]

# first month with a 5m/15m market per asset (01_markets.py)
FIRST_1S = {"BTC": "2025-09", "ETH": "2025-09", "SOL": "2025-10", "XRP": "2025-10",
            "DOGE": "2026-03", "BNB": "2026-03"}








############################################################
# fetch
############################################################
#
# GET with a few retries (the bulk host occasionally drops
# connections); returns the body, or None on HTTP 404 —
# a month the series does not have.
#
# Used by:
#   - download_month (below)
############################################################

def fetch(url):
    for attempt in range(5):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            err = e
        except Exception as e:
            err = e
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"{url}: {err}")








############################################################
# download_month
############################################################
#
# One (market, symbol, interval, month): download, verify
# sha256, parse and write the parquet. Returns the row
# count, 0 when Binance has no such file.
#
# Used by:
#   - main (below)
############################################################

def download_month(market, symbol, interval, month):
    out = kline_path(symbol, interval, month)
    if os.path.exists(out):
        return -1


    # STEP 1: fetch the zip and its checksum file
    # ===========================================
    prefix = "spot" if market == "spot" else "futures/um"
    name = f"{symbol}-{interval}-{month}.zip"
    url = f"{BASE}/{prefix}/monthly/klines/{symbol}/{interval}/{name}"
    body = fetch(url)
    if body is None:
        return 0
    check = fetch(url + ".CHECKSUM")
    if check is not None and check.split()[0].decode() != hashlib.sha256(body).hexdigest():
        raise RuntimeError(f"checksum mismatch: {name}")


    # STEP 2: parse the CSV (header row only in futures)
    # ==================================================
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        raw = z.read(z.namelist()[0])
    has_header = not raw[:1].isdigit()
    k = pd.read_csv(io.BytesIO(raw), header=0 if has_header else None, usecols=range(6))
    k.columns = ["t", "o", "h", "l", "c", "v"]


    # STEP 3: open time → epoch seconds (µs in 2025+ spot,
    # ms in futures) and write
    # ====================================================
    t = k["t"].astype("int64")
    k["t"] = t // 1_000_000 if t.iloc[0] > 10**14 else t // 1000
    os.makedirs(os.path.dirname(out), exist_ok=True)
    k.to_parquet(out + ".part", index=False, compression="zstd")
    os.replace(out + ".part", out)
    return len(k)








############################################################
# main
############################################################
#
# All 1m months first (small), then the 1s months.
#
# Used by:
#   - run_all.sh (step 2)
############################################################

def main():
    os.makedirs(BINANCE, exist_ok=True)
    jobs = [(a, "1m", m) for a in SYMBOLS for m in MONTHS_1M]
    jobs += [(a, "1s", m) for a, first in FIRST_1S.items() for m in MONTHS_1M if m >= first]
    for asset, interval, month in jobs:
        market, symbol = SYMBOLS[asset]
        t = time.time()
        n = download_month(market, symbol, interval, month)
        state = "cached" if n < 0 else ("missing" if n == 0 else f"{n:,} rows")
        print(f"{symbol} {interval} {month}: {state} ({time.time() - t:.0f}s)", flush=True)








if __name__ == "__main__":
    main()
