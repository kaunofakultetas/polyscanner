############################################################
#  [*] 09_binance — reference klines for the matching methods
#
#  Downloads Binance kline zips from data.binance.vision
#  (public bulk data, reachable from research containers),
#  verifies each against its .CHECKSUM (sha256) and writes
#  cache/binance/<interval>/<SYMBOL>-<period>.parquet (t =
#  open second, o/h/l/c/v), where period is a month
#  (monthly zip) or a day (daily zip — months not published
#  yet). Months the crypto_updown study already holds
#  (research/crypto_updown/cache/binance, ≤ 2026-04) are
#  read from there instead (identify_common.kline_file).
#
#    1m  — the 7 assets, 2026-05 → 2026-08 monthly and
#          September 2026 daily (outcome matching of the
#          chain-only months)
#    1m  — CANDIDATES (spot) and FUTURES_CANDIDATES (USD-M
#          TradFi perps), September daily: the universe the
#          8th series (added after July) is matched against,
#          2026-08 monthly (the August account generations)
#          and 2026-04/05 monthly (the same universe for the
#          outcome-matching validation on the truth months)
#
#  Timestamp units: spot files are in MICROseconds since
#  2025, USD-M futures files in milliseconds with a header
#  row (same handling as crypto_updown/02_binance.py).
############################################################


import hashlib
import io
import os
import sys
import time
import urllib.error
import urllib.request
import zipfile

import pandas as pd

sys.path.insert(0, "/research/updown_identify")
from identify_common import SYMBOLS, kline_file  # noqa: E402

BASE = "https://data.binance.vision/data"

# large Binance USDT spot pairs a new up/down series could
# be about (the 7 above are always included)
CANDIDATES = [
    "ADA", "LINK", "AVAX", "LTC", "TRX", "DOT", "BCH", "SUI", "TON", "SHIB", "PEPE", "XLM", "HBAR",
    "NEAR", "APT", "ARB", "OP", "UNI", "AAVE", "ETC", "FIL", "ATOM", "ICP", "WIF", "BONK", "ENA",
    "TAO", "ZEC", "SEI", "TIA", "INJ", "WLD", "ONDO", "FET", "RENDER", "PAXG", "TRUMP", "PENGU",
    "VIRTUAL", "POL", "ALGO", "JUP", "CRV", "LDO", "PUMP", "XAUT", "MNT", "KAS", "FLOKI", "WLFI",
]

# Binance USD-M TradFi perpetuals (gold, silver, equities):
# a new resolver series need not be a crypto asset
FUTURES_CANDIDATES = ["XAU", "XAG", "TSLA", "NVDA", "AAPL", "MSFT", "AMZN", "GOOGL", "META", "COIN", "MSTR"]

MONTHS_1M = ["2026-05", "2026-06", "2026-07", "2026-08"]
SEPTEMBER_DAYS = [d.strftime("%Y-%m-%d") for d in pd.date_range("2026-09-01", "2026-09-27")]








############################################################
# fetch
############################################################
#
# GET with retries; the body, or None on HTTP 404 (a
# series or period Binance does not have).
#
# Used by:
#   - fetch_period (below)
############################################################

def fetch(url):
    err = None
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
# fetch_period
############################################################
#
# One (market, symbol, interval, period) → parquet. Returns
# the row count, -1 when already cached, 0 when Binance has
# no such file.
#
# Used by:
#   - main (below)
############################################################

def fetch_period(market, symbol, interval, period):
    out = kline_file(symbol, interval, period)
    if os.path.exists(out):
        return -1


    # STEP 1: the zip (monthly or daily) and its checksum
    # ===================================================
    prefix = "spot" if market == "spot" else "futures/um"
    freq = "daily" if len(period) == 10 else "monthly"
    name = f"{symbol}-{interval}-{period}.zip"
    url = f"{BASE}/{prefix}/{freq}/klines/{symbol}/{interval}/{name}"
    body = fetch(url)
    if body is None:
        return 0
    check = fetch(url + ".CHECKSUM")
    if check is not None and check.split()[0].decode() != hashlib.sha256(body).hexdigest():
        raise RuntimeError(f"checksum mismatch: {name}")


    # STEP 2: CSV → parquet, open time in epoch seconds
    # =================================================
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        raw = z.read(z.namelist()[0])
    has_header = not raw[:1].isdigit()
    k = pd.read_csv(io.BytesIO(raw), header=0 if has_header else None, usecols=range(6))
    k.columns = ["t", "o", "h", "l", "c", "v"]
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
# Used by:
#   - run_all.sh
############################################################

def main():
    jobs = [(m, s, "1m", p) for m, s in SYMBOLS.values() for p in MONTHS_1M + SEPTEMBER_DAYS]
    jobs += [("spot", f"{c}USDT", "1m", p) for c in CANDIDATES for p in SEPTEMBER_DAYS]
    jobs += [("um", f"{c}USDT", "1m", p) for c in FUTURES_CANDIDATES for p in SEPTEMBER_DAYS]
    jobs += [("spot", f"{c}USDT", "1m", m) for c in CANDIDATES for m in ("2026-04", "2026-05", "2026-08")]
    jobs += [("um", f"{c}USDT", "1m", "2026-08") for c in FUTURES_CANDIDATES]
    missing = set()
    for market, symbol, interval, period in jobs:
        if symbol in missing:
            continue
        n = fetch_period(market, symbol, interval, period)
        if n == 0:
            print(f"{symbol} {interval} {period}: missing", flush=True)
            if period in (SEPTEMBER_DAYS[0], SEPTEMBER_DAYS[-10]):
                missing.add(symbol)
            continue
        elif n > 0:
            print(f"{symbol} {interval} {period}: {n:,} rows", flush=True)








if __name__ == "__main__":
    main()
