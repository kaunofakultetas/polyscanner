# crypto_updown — are Polymarket's short "Up or Down" crypto markets efficient?

Study of the `crypto_updown` category (BTC / ETH / SOL / XRP / DOGE / BNB / HYPE; windows of 5m, 15m, 1h, 4h, 1d) against the underlying's price path from Binance. Tape: the clean V1 tape (`trades_v`) up to the cutover (2026-04-28 11:50 UTC). One time split everywhere: **TRAIN = windows starting before 2026-02-01; TEST = 2026-02-01 → cutover**. Unless stated otherwise, CIs are 95% day-clustered bootstraps (1,000 draws). Days are the cluster because a UTC day's windows share one volatility regime and the assets move together.

## Executive summary

1. **Universe.**
   - 320,033 crypto Up/Down markets were mapped from slug and question to (asset, horizon, window); 251,636 of them traded before the cutover.
   - That is 743.2M fills (479.1M maker, 264.1M taker) and $4.60B of maker notional; BTC is about 73% of it.
   - **5m markets were listed from 2025-12-18 but first traded on 2026-02-12**, so 5m has no TRAIN period. Every 5m result is a pure out-of-sample transfer from 15m.
2. **Binance reproduces the resolutions.**
   - Hourly = the Binance 1h candle (99.99%).
   - Daily = the noon-ET 1m close against the previous day's (100%).
   - 5m/15m/4h resolve on an aggregated feed (Chainlink Data Streams). The mean of the last three Binance 1s closes reproduces it: 97.37% [97.29, 97.45] (5m), 98.76% (15m), 99.43% (4h).
   - **Every miss is in a window that moved less than 5 bp.** That implies about 0.7–1.0 bp of noise between the resolving feed and Binance.
3. **Q1: the market is well calibrated, but the Binance fair value still adds information.**
   - Market prices are calibrated within about 1 pp in every 5% bin.
   - The fair value (FV) is a driftless diffusion, Φ(r/√(k²σ²t + s²)). σ is 1h realized vol or a 1h-half-life EWMA; k (0.82–0.90) and a tail floor ε = 0.75% are fitted on TRAIN.
   - Out of sample it beats the last trade on 15m (Δ log-loss −0.0050 [−0.0074, −0.0025]), 1h (−0.0065 [−0.0099, −0.0024]) and 4h (−0.015 [−0.021, −0.009]). On 5m it ties (−0.0012 [−0.0042, +0.0017]).
   - A logistic blend of market and FV, fitted on TRAIN, beats the market in every TEST horizon × phase (e.g. 15m late −0.0089 [−0.0118, −0.0060]).
   - **Even when the last fill is at most 1 s old, the outcome moves about 0.4× the FV gap** (15m TEST slope 0.41 [0.34, 0.49]; 5m 0.39 [0.34, 0.44]).
4. **Q2: prices catch up within seconds, and the fastest takers collect the stale quotes.**
   - After a jump of at least 10 pp in the FV within 3 s (273k TEST events), the market absorbs 13–15% of the jump after 2 s, about 60% after 4 s, 84% after 6 s and 93–96% after 30 s (on-chain time).
   - The half-life is about 3.5 s in TEST, down from about 4.6 s in 15m TRAIN.
   - Takers who hit the stale side earned, per $ at resolution: **+21%** [18.5, 23.5] 1–2 s after the jump (15m TEST); +13% at 3–4 s; +4.7% at 5–6 s; about 0 after 10 s.
   - These pick-offs are 4.6% of 5m/15m taker volume in TEST ($116M). The top 100 pick-off wallets take 52% of it, and all of them are profitable.
5. **Q3: no Up bias and no clock effects. Mean reversion between consecutive windows is real but mostly priced.**
   - P(Up) is 49.9% [49.6, 50.3] (5m TEST).
   - The last pre-window price averages 0.500. Bias: −0.1 pp [−0.6, +0.4] (5m) and +0.3 pp [−0.6, +1.3] (15m).
   - No hour-of-day or weekday effect survives multiple testing (144 cells, max |z| 3.35; TRAIN/TEST hourly profiles correlate at most 0.34).
   - 15m outcomes mean-revert: P(Up | prev Up) − P(Up | prev Down) = **−5.8 pp [−7.2, −4.5]** in TEST and −5.6 pp in TRAIN. The effect is in Binance itself (−4.9 pp BTC, −6.7 pp ETH), with zero return autocorrelation.
   - The open price captures about 80% of it; the unpriced −1.6 pp [−3.0, −0.1] is below fees.
6. **Q4: PnL flows from a long tail of small takers to a few hundred maker-heavy bots.**
   - **Concentration:** 466k wallets traded in TEST. The top 10 / 100 / 1,000 hold 10.5% / 30.8% / 59.3% of wallet volume.
   - **Top 100:** 61–68% of their volume is maker volume. They made +$28.1M gross and +$22.5M after modelled taker fees; 91 of the 100 are net profitable.
   - **Tail:** 687k wallets lost −$31.5M gross (−1.8% per $) and −$40.5M net.
   - **Styles:**
     - *Late-certainty bots* put ≥ 90% of their volume at p ≤ 0.1 or ≥ 0.9. The #1 wallet by volume is one: $152M traded, +$1.03M [0.71, 1.34].
     - *Maker/latency hybrids*: #2 made +$2.40M [2.02, 2.77], and 12.8% of its taker volume is pick-offs.
7. **Fees, recovered from the tape.** V1 charges a taker BUY's fee in outcome tokens. Wallets that fully exit therefore keep an exact residual, and the residual dates the regimes:
   - **None:** fee-free until 2026-01-06 on 15m and until 2026-03-05 on 1h/4h. 5m charged fees from launch.
   - **Regime A:** 0.25·(p(1−p))² of notional, 1.56% at p = 0.5. The measured residuals match this curve within 1–2%.
   - **Regime B:** from **2026-03-31** on every horizon, 0.0722·(1−p): 3.6% at p = 0.5 and about 7% on long shots.
8. **Q5: the best out-of-sample rule is a stale-quote taker.** It was picked from 80 variants on 15m TRAIN only and tested once.
   - **Rule:** when maker liquidity trades at least 0.20 below the tail-floored FV (either side), take it. One trade per window.
   - **Evidence:** fills that arrive 4–8 s after the decision (D = 4 s, W = 5 s).
   - **TEST results:**

     | | gross per $ | net of the actual fee schedule | cost per day |
     |---|---|---|---|
     | 15m | +18.9% [9.6, 29.9] | **+17.1% [7.9, 28.1]** | $8.3k |
     | 5m (transfer) | +8.3% [4.1, 13.0] | **+6.4% [2.2, 11.1]** | $29k |

   - That is about $107k (15m) + $139k (5m) net over the TEST period, an upper bound.
9. **But it is a latency race, it is lumpy, and it is closing.**
   - **Delay:** if our fills can only come ≥ 6 s after the decision, the edge is gone: 15m +4.3% [−2.0, +11.5] net; 5m −3.1% [−6.2, −0.2].
   - **Assets:** only BTC (and the tiny DOGE/BNB books) is robustly positive. SOL and XRP 5m are negative.
   - **Lumpiness:** the top 1% of trades (mostly long shots bought at ≤ 0.10 while FV ≥ 0.30) carry 63% of 15m PnL and about all of 5m PnL. Without them, 15m earns +9% per $ and 5m about 0.
   - **Trend:** 5m net fell from +22% (Feb) to +5% (Mar) and −1.3% [−6.8, +5.5] (Apr).
   - Only a sub-second, Binance-reactive taker could trade it, and it would mostly displace the existing bots.
10. **Main caveats.**
    - On-chain block time lags the off-chain match, so every latency here is an upper bound.
    - Execution treats observed fills as evidence of liquidity; queue position and competition are not modelled.
    - Fees are modelled. SELL-side and 1d fees are assumed, and maker rebates are unknown.
    - HYPE has no Binance spot pair (1m futures only), so it is out of the second-level work.
    - Wallet PnL is gross unless stated.

## 1. Data and mapping (01_markets.py, 03_tape.py)

The `crypto_updown` category holds 323,783 markets. The 3,750 non-crypto ones are dropped: stocks, FX, approval polls and "after earnings" markets match the same "up or down" rule. The rest fall into five slug families:

| family | slug | window source | markets | traded | maker $ |
|---|---|---|---:|---:|---:|
| 5m | `<a>-updown-5m-<epoch>` | slug epoch = start | 166,269 | 119,433 | 1.68B |
| 15m | `<a>-updown-15m-<epoch>`; `<a>-up-or-down-15m-<epoch>` (Sep–Oct 2025) | slug epoch | 91,677 | 91,152 | 1.83B |
| 1h | `<name>-up-or-down-<month>-<d>[-<yyyy>]-<h><am/pm>-et` | ET time in the question (DST-aware) | 34,101 | 34,068 | 0.84B |
| 4h | `<a>-updown-4h-<epoch>` | slug epoch | 5,289 | 5,264 | 0.03B |
| 1d | `<name>-up-or-down-on-<month>-<d>[-<yyyy>]` | noon ET on D−1 → noon ET on D | 1,719 | 1,719 | 0.22B |

Counts are markets whose window starts before the cutover. "Traded" means at least one maker fill.

- **Window checks.** Every slug-epoch start agrees with the clock time printed in the question. The only disagreements are 382 hourly markets whose `end_date` was bulk-edited to 2026-04-16; their windows are taken from the question text.
- **First traded window:**

  | horizon | first traded window |
  |---|---|
  | 15m | BTC/ETH 2025-09-13; SOL/XRP 2025-10-27; DOGE/BNB/HYPE 2026-03-13 |
  | 5m | BTC 2026-02-12; ETH/SOL/XRP 2026-02-18; DOGE/BNB/HYPE 2026-03-13 |
  | 1h | 2025-05 |
  | 4h | 2025-10-15 |
  | 1d | 2025-03 |

- **Fill extraction.** One pass over the tape, month by month, over [first window − 3 days, last window + 7 days]. It recovered 743.2M fills, the same as the unbounded count. Detail by month × horizon × asset: `results/coverage_markets.csv` and `coverage_tape.csv`.
- **Reference prices** (data.binance.vision, every zip sha256-verified):
  - spot 1m klines for all assets, 2025-02 → 2026-04;
  - spot 1s klines for the 5m/15m era (every second is present);
  - USD-M 1m klines for HYPE, which has no Binance spot pair.

## 2. Does Binance reproduce the resolutions? (04_validate.py)

Up means close ≥ open (a tie counts as Up). Daily markets instead require close(D) > close(D−1). Agreement with `win1` on resolved markets:

| horizon | rule | n | agreement [Wilson 95%] |
|---|---|---:|---|
| 5m | mean of last 3 1s closes before start vs before end | 141,116 | 97.37% [97.29, 97.45] |
| 15m | same | 83,299 | 98.76% [98.68, 98.83] |
| 4h | same | 4,764 | 99.43% [99.18, 99.61] |
| 1h | Binance 1h candle (1m open at start → last 1m close) | 31,975 | 99.99% [99.97, 99.995] |
| 1d | 12:00-ET 1m close on D vs D−1 | 1,611 | 100% [99.76, 100] |

**5m per asset** is 96.8–97.7%; BTC (96.9%) and DOGE (96.8%) are just under 97%. I investigated three levers:

- **Timing.** The last trade before each boundary gives 96.98%. Shifting both boundaries by ±1–5 s only makes it worse; the best shift, −1 s, gives 97.14%.
- **Smoothing.** Averaging the last 3 seconds works best (97.37%). Averaging 5 or 10 seconds is worse.
- **Move size.** Misses happen only near zero:

  | |move| | < 0.5 bp | 0.5–1 bp | 1–2 bp | 2–5 bp | > 5 bp |
  |---|---:|---:|---:|---:|---:|
  | agreement | 64% | 85% | 96% | 99.7% | ≥ 99.94% |

This is the signature of a different, smoothed multi-venue feed. The market rules name Chainlink Data Streams, which data.binance.vision cannot provide. I model the resolving feed as the Binance move plus N(0, s²) noise. The TRAIN MLE is s = 0.65–0.85 bp (5m), 0.70–1.05 bp (15m) and 1.75 bp (4h). s enters the fair value, so near-zero moves at the very end become coin flips.

## 3. Q1 — market price vs a diffusion fair value (05_panel.py, 06_fairvalue.py)

**Panel.** Checkpoints sit at f ∈ {0.1, …, 0.9, 0.95, 0.99} of each resolved window. That gives 2.89M rows; 2.08M have every forecaster defined and are scored.

- **Market forecast.** p1 of the last maker fill strictly before τ, at most max(10 s, H/10) old. This "p_last" had the best TRAIN log-loss, beating the last-buy/last-sell midpoint and a VWAP.
- **FV inputs.** r = ln(S_τ/S_open), where S_open is the mean-of-3 opening price and S_τ the last Binance 1s close before τ.
- **Volatility.** σ comes from 1m klines closed by τ, via four estimators: rv15m, rv1h, rv24h, and an EWMA with a 60-minute half-life.
- **Fitted on TRAIN, per horizon:**

  | horizon | σ estimator | k |
  |---|---|---:|
  | 5m | rv1h | 0.90 |
  | 15m | EWMA | 0.82 |
  | 1h | EWMA | 0.88 |
  | 4h | EWMA | 0.90 |
  | 1d | rv24h | 1.14 |

  - k < 1 means 1m-return variance slightly overstates the variance that matters at these horizons.
  - The 5m fit uses its Dec–Jan windows, which resolved without any trading.
- **Tail floor.** The raw FV is over-confident in its tails: in its lowest 5% bin it predicts 0.9% Up, but 2.3% of those windows go Up.
  - A TRAIN tail floor, fv_cal = ε/2 + (1−ε)·FV, fixes most of this: ε = 0.75% (5m, 15m, 1d), 0.5% (1h), 0 (4h).
  - A logistic recalibration came out as the identity, so it is not used.

**Log-loss on identical rows** (per checkpoint row). The last column is the day-clustered CI of the difference; negative means FV is better.

| horizon | period | n | market | FV (EWMA or rv1h) | fv_cal | Δ fv_cal − market |
|---|---|---:|---:|---:|---:|---|
| 5m | test | 933,251 | 0.4319 | 0.4328 | 0.4307 | −0.0012 [−0.0042, +0.0017] |
| 15m | train | 438,587 | 0.4049 | 0.4029 | 0.4023 | −0.0026 [−0.0064, +0.0010] |
| 15m | test | 371,605 | 0.3995 | 0.3956 | 0.3946 | **−0.0050 [−0.0074, −0.0025]** |
| 1h | train | 191,908 | 0.4079 | 0.4090 | 0.4089 | +0.0010 [−0.0040, +0.0063] |
| 1h | test | 88,766 | 0.3793 | 0.3727 | 0.3729 | **−0.0065 [−0.0099, −0.0024]** |
| 4h | train | 21,606 | 0.4319 | 0.3951 | 0.3951 | **−0.0368 [−0.0446, −0.0301]** |
| 4h | test | 21,336 | 0.4125 | 0.3973 | 0.3973 | **−0.0152 [−0.0209, −0.0096]** |
| 1d | train | 12,528 | 0.4341 | 0.4666 | 0.4648 | +0.0307 [+0.021, +0.041] |
| 1d | test | 3,649 | 0.4394 | 0.4164 | 0.4110 | −0.0285 [−0.044, −0.014] |

- **5m by checkpoint.** The market wins 15–30 s before the end (f = 0.9/0.95), where the diffusion is over-confident. The FV wins 3 s before the end (f = 0.99: −0.012 [−0.021, −0.004]).
- **4h** books are thin, so the FV wins clearly.
- **1d** flips sign between periods: the sample is small and long-horizon volatility errors are large.

**Blend** (`q1_blend.csv`). logit(P) = b0 + b_m·logit(p_mkt) + b_f·logit(FV), fitted on TRAIN per horizon × phase and scored on TEST.

- **15m:** b_m ≈ 0.54–0.61 and b_f ≈ 0.41–0.61 (SE ≈ 0.04). The market and the FV carry comparable, separate information.
- **Gain over the market on TEST:**

  | horizon | early | mid | late |
  |---|---:|---:|---:|
  | 15m | −0.0056 | −0.0072 | −0.0089 |
  | 1h | −0.0042 | −0.0070 | −0.0133 |

- **4h:** b_m ≈ 0.1, so the FV dominates the blend.

**Is the residual just staleness?** Slope of (y − p) on the gap (fv_cal − p), by the age of the last fill (`q1_residual_by_age.csv`). A slope of 1 would mean the market price, not the FV, was wrong.

| age of last fill | 5m test | 15m test | 15m train | 1h test |
|---|---|---|---|---|
| ≤ 1 s | 0.39 [0.34, 0.44] | 0.41 [0.34, 0.49] | 0.39 [0.32, 0.46] | 0.28 [0.11, 0.49] |
| 3–6 s | 0.57 [0.53, 0.60] | 0.60 [0.53, 0.68] | 0.56 [0.46, 0.67] | 0.57 [0.38, 0.75] |
| 15–30 s | 0.81 [0.77, 0.86] | 0.84 [0.76, 0.91] | 0.73 [0.62, 0.83] | 0.69 [0.52, 0.85] |

A stale last trade is mostly just stale. But even the freshest prints leave 0.3–0.4 of the gap unexplained. Bid-ask bounce (±0.5–1 c against a mean |gap| of 4–6 c) can account for at most about 0.01 of that slope.

## 4. Q2 — latency and stale quotes (07_latency.py)

**Grid.** For every 5m/15m window with Binance 1s data (all assets except HYPE), I build a per-second grid:
- the market price: the last maker fill by block time;
- the FV, with the settings chosen on TRAIN in Q1;
- the taker volume on each side.

**Events.** An event is |FV(j) − FV(j−3)| ≥ 0.10 with a market price no more than 10 s old before the jump. Events are limited to one per 30 s per window and must fall inside [10 s, H − 31 s].

**Absorbed share of the jump**, Σ sign·(p(j+L) − p(j−3)) / Σ|ΔFV|, by on-chain lag L:

| | events | L = 0 | 1 s | 2 s | 3 s | 4 s | 6 s | 10 s | 30 s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 15m train | 100,205 | 3% | 5% | 10% | 22% | 42% | 70% | 78% | 82% |
| 15m test | 82,210 | 3% | 5% | 13% | 34% | 60% | 84% | 89% | 93% |
| 5m test | 190,830 | 3% | 7% | 15% | 37% | 64% | 84% | 90% | 96% |

- **No anticipation.** 5 s before the jump the market has moved −1.4%, i.e. not ahead of Binance.
- **Half-life.** About 3.5 s in TEST vs 4.6 s in 15m TRAIN; the market got faster.
- **By asset** (5m TEST, share absorbed at 6 s): BTC 87%, ETH 102%, XRP 93%, SOL 82%, BNB 53%, DOGE 38%. DOGE and BNB (listed March 2026) are thin and slow.
- **Mispricing decay.** Autocorrelation φ(k) of x = FV − p at the one-second level (15m TEST):

  | k | 1 s | 5 s | 10 s | 60 s |
  |---|---:|---:|---:|---:|
  | φ(k) | 0.93 | 0.71 | 0.64 | 0.52 |

  About half of the variance is a transient that decays within about 5 s; the rest is persistent disagreement with the model.

**Stale fills** (TEST): taker fills in the jump direction after an event, i.e. buying the side that just became more likely. Returns are per $ of taker cost; the last column nets a flat 3% fee.

| lag after event | 15m $ volume | 15m edge vs FV | 15m realized PnL [CI] | 5m realized PnL [CI] | 15m / 5m net of 3% |
|---|---:|---:|---|---|---|
| 1–2 s | 2.8M | +23.5% | **+21.0% [18.5, 23.5]** | +21.9% [20.6, 23.0] | +18.0% / +18.9% |
| 3–4 s | 7.6M | +14.6% | +13.1% [11.4, 14.8] | +11.9% [11.0, 12.7] | +10.1% / +8.9% |
| 5–6 s | 9.1M | +8.6% | +4.7% [2.9, 6.2] | +4.7% [3.9, 5.5] | +1.7% / +1.7% |
| 7–10 s | 11.7M | +5.3% | +2.7% [1.1, 4.3] | +1.9% [1.1, 2.7] | −0.3% / −1.1% |
| 11–30 s | 39.1M | ≈ +3% | ≈ +1% | ≈ 0 | < 0 |

TRAIN looks the same: +24.1% at 1–2 s, +15.4% at 3–4 s, +6.2% at 5–6 s. The profit sits in the first 4–6 s and goes to the fastest takers (§6).

**Settlement lag.** On-chain time is settlement time. The first response shows up 1–2 s after a Binance move, even though the fastest bots react immediately. So the match-to-block delay is at most about 1–2 s, and a fill printed L seconds after the jump was matched roughly L − 1.5 s after it.

## 5. Q3 — structural biases (08_biases.py)

**Base rate and open price** (`q3_open_bias.csv`). p_open is the last maker fill before the window starts.

| horizon | period | P(Up) [CI] | mean p_open | bias = mean(p_open − y) [CI] |
|---|---|---|---:|---|
| 5m | test | 49.9% [49.6, 50.3] | 0.5005 | −0.1 pp [−0.6, +0.4] |
| 15m | train | 49.6% [49.0, 50.2] | 0.5003 | +0.3 pp [−0.5, +1.0] |
| 15m | test | 49.9% [49.2, 50.6] | 0.5013 | +0.3 pp [−0.6, +1.3] |
| 1h | train / test | 50.7% / 49.5% | 0.503 / 0.502 | −0.4 / +1.2 pp (ns) |

'Up' is not overpriced at the open, and no single asset × horizon cell is significant.

**Time of day and weekday** (`q3_hour.csv`, `q3_dow.csv`). There are 144 ET-hour cells (5m/15m/1h × period).
- The largest |z| is 3.35 (1h TRAIN, 17:00, 58.9% Up). That is below the Bonferroni bar of about 3.45, and it reverses in TEST (18:00, 33.8%).
- Hourly profiles correlate only 0.26–0.34 between TRAIN and TEST.
- No clock effect is tradable.

**Consecutive windows** (`q3_momentum.csv`). "diff" is P(Up | previous window Up) − P(Up | previous window Down), for windows of the same asset and horizon that touch.

| horizon | TRAIN diff | TEST diff | TEST unpriced part (y − p_open) |
|---|---|---|---|
| 5m | −1.8 pp [−2.8, −0.7] (outcomes only) | −0.7 pp [−1.8, +0.4] | −0.5 pp [−1.8, +0.8] |
| 15m | −5.6 pp [−6.9, −4.5] | **−5.8 pp [−7.2, −4.5]** | −1.6 pp [−3.0, −0.1] |
| 1h | −1.5 pp [−3.4, +0.1] | −3.8 pp [−6.3, −1.5] | −0.2 pp [−3.6, +3.1] |
| 4h | −4.1 pp | −4.5 pp | −8 pp [−16, −0.5] (n = 923) |

- **The 15m effect is in the underlying.** On contiguous Binance 15m windows (Oct 2025 – Apr 2026) the diff is −4.9 pp (BTC) and −6.7 pp (ETH). Yet the 15m return autocorrelation is only −0.02 / −0.00. It is a sign effect (more small reversals), not a return effect.
- **The market prices about 80% of it.** p_open is 0.525 after a Down window and 0.477 after an Up window.
- **Too small to trade.** The unpriced 1–2 pp per $ is below the 1.5–3.6% taker fee.

## 6. Q4 — who trades them (09_wallets.py)

**Accounting.** Each wallet is scored on all of its own rows. PnL = Σ cash + win1·Σ tok1 over resolved markets. This is **gross**: the tape carries no fees or rebates. "Net" subtracts the taker fees modelled with the §7 schedule.

**Concentration** (`q4_concentration.csv`): share of wallet volume held by the top wallets.

| period / horizon | wallets | matched $ | top 1 | top 10 | top 100 | top 1,000 | HHI |
|---|---:|---:|---:|---:|---:|---:|---:|
| test, all | 465,905 | 2.84B | 2.7% | 10.5% | 30.8% | 59.3% | 0.0021 |
| train, all | 325,346 | 1.83B | 1.7% | 10.2% | 35.4% | 62.7% | 0.0022 |
| test 5m | 314,475 | 1.69B | 3.1% | 10.6% | 31.8% | 61.7% | 0.0025 |
| test 15m | 170,225 | 0.80B | 2.3% | 14.7% | 39.5% | 69.8% | 0.0034 |

**PnL by volume rank, all periods** (`q4_rank_buckets.csv`):

| rank | wallets | volume share | maker share | gross PnL | per $ | profitable | est. taker fees | net PnL | profitable (net) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1–10 | 10 | 8.1% | 68% | +$9.19M | +1.23% | 100% | $1.31M | +$7.88M | 100% |
| 11–100 | 90 | 19.2% | 61% | +$18.93M | +1.10% | 93% | $4.34M | +$14.59M | 90% |
| 101–1,000 | 900 | 28.2% | 56% | +$12.66M | +0.52% | 70% | $6.52M | +$6.14M | 60% |
| 1,001–10,000 | 9,000 | 24.4% | 37% | −$9.41M | −0.45% | 38% | $8.64M | −$18.05M | 31% |
| 10,001+ | 687,485 | 20.1% | 23% | −$31.50M | −1.82% | 31% | $8.96M | −$40.46M | 29% |

- **Zero-sum check.** Gross PnL sums to about 0, as it should.
- **Where it goes.** The top 1,000 wallets (0.14% of wallets) earn everything the tail loses.
- **Top 10 over time.** +$3.0M in TRAIN and +$6.2M in TEST.

**Styles of the winners** (`q4_top_wallets.csv`, `q4_style_profile.csv`).

*Late-certainty bots*
- ≥ 90% of volume at p ≤ 0.1 or ≥ 0.9, with 20–30% of it in the last 10% of the window or after it closes. Mostly makers.
- The #1 wallet by volume is one: $152M, 58k markets, +$1.03M [0.71, 1.34], +0.7% per $. #7, #10, #14, #20, #27, #35 and #45 are the same type.
- Thin margins: −0.5% to +0.7% per $.

*Maker/latency hybrids*
- Trade at mid-range prices; 55–65% maker volume; 8–19% of their taker volume is pick-offs.
- #2 made +$2.40M [2.02, 2.77] (+2.6% per $); #3 made +$1.71M [1.45, 2.00].

*Stale-quote pick-offs* (`q4_pickoff.csv`)
- Defined as taker fills in the FV-jump direction 1–10 s after a Q2 event.
- Volume: $116M in TEST (4.6% of 5m/15m taker volume), up from $37M (3.2%) in TRAIN.
- The top 10 pick-off wallets take 18% of it and the top 100 take 52%. All 100 are profitable (+$24.8M gross) while holding 18.5% of volume.

*The maker side overall* (`q4_role_pnl.csv`)
- Makers earned +0.35% per $ on 5m TEST and +0.28% on 15m TRAIN, before rebates. Takers lost the same amount, before fees.

## 7. Taker fees — recovered from the tape (11_fees.py)

**Method.** The tape has no fee column. However, V1 deducts a taker BUY's fee from the tokens received, while `OrderFilled` reports the pre-fee amount. So a wallet that buys B tokens as a taker and later sells everything it holds (S ≥ 0.9·B) keeps a residual R = B − S that equals the fee.
- **Sample.** 3.93M such "full exits" (BTC/ETH; 5m, 15m, 1h, 4h).
- **Signal.** In fee-free months about 55% of them have R = 0 exactly; under fees, fewer than 1% do.

| regime | 15m | 5m | 1h / 4h | fee per $ of notional (p = price of the token) |
|---|---|---|---|---|
| none | → 2026-01-06 | — | → 2026-03-05 | 0 |
| A | 2026-01-07 → 03-30 | 2026-02-12 (launch) → 03-30 | 2026-03-06 → 03-30 | **0.25·(p(1−p))²** (1.56% at 0.5, 1.0% at 0.28, 0.3% at 0.88) |
| B | 2026-03-31 → | 2026-03-31 → | 2026-03-31 → | **0.0722·(1−p)** (3.6% at 0.5, 6.9% at 0.05, 0.7% at 0.9) |

- **Regime A fit.** For p in 0.2–0.8, the median R/B divided by the curve is 1.00–1.02 (`fees_residual_by_price.csv`).
- **Regime B fit.** The daily median of R/B/(1−p) is 0.0721–0.0724 on every day from 2026-03-31. Mar 30 is the switch day (`fees_daily.csv`).
- **Scope.** The schedule is measured on taker BUYs. SELL fees are charged in USDC and are invisible here; I model them the same way. Maker rebates (which the fees reportedly fund) cannot be measured.

## 8. Q5 — tradable rules under a strict time split (10_rules.py)

**Rule family: FV-gap taker.**
- **Decision.** At the end of every second j of a 5m/15m window, using Binance data up to j and fills up to j.
- **Order.** An IOC buy of Up at FV − θ, or of Down at (1 − FV) − θ.
- **Fill test.** The order counts as filled only if on-chain maker fills on that side exist in [j + D, j + D + W) and **every** fill of that second is inside the limit.
- **Price and size.** That second's VWAP and that second's maker volume.
- **Limits.** One trade per window (the earliest); the market must have traded in the last 30 s.

**TRAIN scan (15m only).**
- **Grid:** θ ∈ {0.03, 0.05, 0.08, 0.12, 0.20} × phase {all, early < 50%, mid 50–80%, late ≥ 80%} × band {any, FV in [0.1, 0.9]} × FV {raw, tail-floored} = **80 variants**, at D = 4 s, W = 5 s.
- **Selection rule:** the highest lower 95% bound of net PnL per $ at a flat 2% fee, with at least 300 trades.
- **Chosen:** **θ = 0.20, all phases, any band, tail-floored FV.**
  - 15,104 TRAIN trades: +24.7% per $ [14.6, 37.6] gross; +22.7% [12.6, 35.6] at a 2% fee.
  - Under the actual schedule (mostly fee-free in TRAIN): +24.2% [14.2, 37.1].
  - The top 20 variants all have positive lower bounds, and the edge rises monotonically with θ.
- **5m** has no TRAIN trades, so it gets the 15m choice unchanged.

**TEST, run once** (`q5_test.csv`; per $ of cost; day-clustered CI):

| horizon | D / W | trades | $ cost (per day) | hit rate | gross PnL per $ | net, flat 3% | net, actual fee schedule |
|---|---|---:|---:|---:|---|---|---|
| **15m** | **4 s / 5 s (main)** | 10,554 | $624k ($8.3k) | 42% | **+18.9% [9.6, 29.9]** | +15.9% [6.6, 26.9] | **+17.1% [7.9, 28.1]** |
| **5m** | **4 / 5 (main)** | 36,354 | $2.17M ($29.0k) | 38% | **+8.3% [4.1, 13.0]** | +5.3% [1.1, 10.0] | **+6.4% [2.2, 11.1]** |
| 15m | 2 / 5 | 10,309 | $585k | 52% | +31.1% [22.1, 41.4] | +28.1% | +29.3% [20.4, 39.5] |
| 15m | 6 / 5 | 12,355 | $617k | 39% | +6.1% [−0.3, +13.2] | +3.1% | +4.3% [−2.0, +11.5] |
| 15m | 8 / 5 | 14,094 | $614k | 38% | +1.3% [−3.5, +6.6] | −1.7% | −0.5% [−5.2, +4.8] |
| 5m | 2 / 5 | 33,158 | $1.94M | 50% | +36.5% [31.8, 41.2] | +33.5% | +34.6% [29.9, 39.2] |
| 5m | 6 / 5 | 42,387 | $2.26M | 35% | −1.2% [−4.3, +1.7] | −4.2% | −3.1% [−6.2, −0.2] |
| 5m | 8 / 5 | 47,557 | $2.36M | 35% | −1.4% [−3.6, +0.9] | −4.4% | −3.3% [−5.6, −1.0] |
| 15m | 4 / 2 | 6,128 | $500k | 50% | +30.1% [17.8, 44.6] | | +28.4% [16.1, 42.7] |
| 15m | 4 / 10 | 15,745 | $730k | 40% | +14.0% [7.1, 22.1] | | +12.2% [5.3, 20.3] |
| 5m | 4 / 2 | 18,658 | $1.56M | 45% | +17.8% [11.7, 24.9] | | +15.9% [9.8, 23.0] |
| 5m | 4 / 10 | 52,041 | $2.63M | 36% | +6.2% [3.0, 9.8] | | +4.2% [1.0, 7.9] |

The mean scheduled fee paid is 1.8% (15m) and 1.9% (5m); in April it is 3.8%.

**By asset** (main setting, net of the actual schedule):

| | BTC | ETH | SOL | XRP | DOGE | BNB |
|---|---|---|---|---|---|---|
| 15m | +23.5% [10.8, 38.0] ($5.5k/day) | +5.0% [−4.2, 16.6] | −2.7% [−12.3, 6.4] | +7.4% [−5.6, 23.3] | +56% ($142/day) | +53% ($96/day) |
| 5m | +8.9% [3.3, 14.9] ($26k/day) | −1.2% [−7.9, 5.6] | −11.1% [−15.6, −5.9] | −8.8% [−14.4, −2.9] | +62% ($379/day) | +81% ($256/day) |

**By month** (net of the actual schedule):

| | Feb | Mar | Apr |
|---|---|---|---|
| 15m | +10.5% [−3.9, 28.6] | +23.8% [9.0, 40.3] | +20.9% [5.1, 40.8] |
| 5m | +22.2% [6.7, 44.1] | +5.2% [0.3, 9.8] | **−1.3% [−6.8, +5.5]** |

**Where the PnL comes from** (`q5_diagnostics.csv`, TEST, gross).

*By execution price:*

| price bought | 15m | 5m |
|---|---|---|
| ≤ 0.10 (long shots while FV ≥ 0.30, i.e. stale quotes after a reversal) | **+717% [99, 1,381]** on only $6.2k of cost | **+290% [99, 557]** on $25.9k |
| mid-priced buckets | +9–14% (0.5–0.7: +13.5% [4.6, 21.9]) | +3–6% (only 0.5–0.7 is significant: +6.3% [2.2, 10.3]) |

*Concentration of PnL:*
- The top 1% of trades by |PnL| carry 63% of 15m TEST PnL and about 100% of 5m TEST PnL (77% in 15m TRAIN).
- Excluding them, PnL per $ is +9.0% (15m) and about 0 (5m).
- Equal-weight per trade: +31% [16, 53] (15m), +11% [7, 16] (5m).

*By window phase:* the 15m edge is spread across all phases (+12–24% in every bucket). The 5m edge sits in the first 75% of the window.

**Capacity** (`q5_mispriced_volume.csv`). Share of all taker volume executed at least θ better than the same-second FV (no delay):

| θ | 15m train | 15m test | 5m test |
|---|---|---|---|
| 0.05 | 10.8% | 12.6% ($90M) | 14.4% ($179M) |
| 0.20 | 0.7% ($5.9M) | 0.7% ($5.1M) | 1.7% ($20.9M) |

At D = 4 s the rule itself captures $8k/day (15m) and $29k/day (5m) of cost. Its net PnL is about $1.4k/day (15m) and $2.2k/day (5m).

This is an **upper bound**. Those fills were taken by actual takers who were at least as fast, and competition for them is not modelled.

**Verdict.** There is an exploitable out-of-sample edge, but it is latency arbitrage:
- **Source:** maker quotes left stale 2–6 s after a Binance move, and occasional long-shot quotes after reversals.
- **Latency:** it disappears once execution comes ≥ 6 s after the decision.
- **Concentration:** in BTC and in a few big trades.
- **Trend:** on 5m it had shrunk to zero by April.

A production system can *measure* this (efficiency monitor, wallet labels). Profiting from it needs sub-second infrastructure, and would mostly displace the existing fast takers.

## 9. Robustness checks and limitations

- **No lookahead.**
  - Signals use only Binance klines closed by the decision second and fills with block time at or before it.
  - Fitted on TRAIN: k, ε, s, the σ estimator, the market representation and the rule.
  - The rule's selection criterion was fixed before the single TEST run. Later reruns only added output columns (fee schedule, equal-weight, diagnostics) to the same deterministic computation.
- **5m has no TRAIN market data.** Its FV parameters come from untraded Dec–Jan windows (FV-only fits) and its rule from 15m.
- **Block time ≠ match time.** Lags are in settlement time, an upper bound on reaction time by about 1–2 s. The D sensitivity is the relevant range.
- **Execution model.** Fills serve as evidence of liquidity. That is conservative on price (every fill of the second must be inside the limit) and optimistic on priority (no queue, no competition). HYPE (no 1s Binance data) is excluded from Q2/Q5.
- **Fees.** Modelled from BUY residuals of BTC/ETH markets only.
  - SELL fees and other assets are assumed to follow the same schedule.
  - 1d fees are not measured and assumed 0.
  - Maker rebates cannot be observed, so maker PnL is understated.
- **Wallet PnL.** Exact up to wallet-to-wallet transfers, neg-risk conversions and redemptions, none of which are on the tape. Single-wallet figures are noisy. Unresolved markets (about 20% of 5m windows at the snapshot) are excluded.
- **Multiple testing.**
  - Q1: 4 σ estimators × 2 k-modes, plus the tail floor, all reported with CIs.
  - Q3: 144 hour cells, Bonferroni-checked.
  - Q5: 80 variants on TRAIN, then one TEST run plus its D/W sensitivity.

## 10. Production spec

**Inputs.** The production `trades` table (`time, block_number, tx_hash, log_index, address, role, direction, usd_amount, token_amount, price, condition_id, nonusdc_side, market_id, event_id`), plus `polyscanner_marketresolution (payout_numerators, winning_index)` and the market catalog (slug, question).

**One new input: Binance 1s klines.** Suggested table: a hypertable `reference_kline_1s(symbol, time, open, close, volume)`.
- Feed: the public websocket `<symbol>@kline_1s` for BTCUSDT, ETHUSDT, SOLUSDT, XRPUSDT, DOGEUSDT and BNBUSDT, and the USD-M `HYPEUSDT` perpetual for HYPE.
- 1m klines are derived from the 1s ones.

**Notation.** `p1 = CASE WHEN nonusdc_side = 'token1' THEN price ELSE 1 - price END`; `up = winning_index = 0` (token1 = "Up").

### P1. Window map

`updown_window(condition_id, asset, horizon, start, end)`, computed on market ingest (rules of `01_markets.py`):

| slug | start | end |
|---|---|---|
| `<a>-updown-(5m\|15m\|4h)-<epoch>`, `<a>-up-or-down-15m-<epoch>` | epoch | start + horizon |
| hourly | ET clock time in the question (DST-aware) | start + 1h |
| daily | noon ET on D−1 | noon ET on D |

Keep only markets whose answers are Up/Down, for the 7 assets.

### P2. Resolution-feed monitor (daily)

Binance proxy of each outcome:

| horizon | Up iff |
|---|---|
| 5m / 15m / 4h | mean(close[start−3 … start−1]) ≤ mean(close[end−3 … end−1]), on 1s klines |
| 1h | 1m open at start ≤ 1m close of the last minute |
| 1d | noon-ET 1m close on D > the same on D−1 |

Compare the proxy with `winning_index`. Alert when daily agreement drops below 96% (5m), 98% (15m) or 99.9% (1h/1d): the reference rule has changed.

### P3. Fair value (every second, per active window)

`FV = Φ(ln(S_t / S_open) / sqrt(k²·σ_t²·(end − t) + s²))`, then `FV_cal = ε/2 + (1 − ε)·FV`.
- S_open as in P2; S_t = the last 1s close.
- σ_t per √s comes from 1m log returns of klines closed by t: rv1h = mean r² of the last 60 minutes ÷ 60; EWMA = r² with a 60-minute half-life; rv24h = the 24-hour analogue.

| horizon | σ_t | k | ε | s (bp) |
|---|---|---:|---:|---|
| 5m | rv1h | 0.90 | 0.0075 | 0.65–0.85 |
| 15m | EWMA | 0.82 | 0.0075 | 0.70–1.05 |
| 1h | EWMA | 0.88 | 0.005 | 0 |
| 4h | EWMA | 0.90 | 0 | 1.75 |
| 1d | rv24h | 1.14 | 0.0075 | 0 |

- s per asset is in `validation_noise.csv`.
- Refit monthly on the trailing 3 months, with the grid search of `06_fairvalue.py`.

### P4. Market price and gap (every second)

- `p_last(t)` = p1 of the last `role = 'maker'` fill with `time ≤ t`; `age = t − time`.
- `gap = FV_cal − p_last`.
- Flag |gap| ≥ 0.10 when age ≤ 10 s (the Q1 residual slope is about 0.4 for fresh prices).

### P5. Efficiency monitor (daily, per asset × horizon, after resolution)

- **Events:** |FV(t) − FV(t−3 s)| ≥ 0.10 with a fresh p_last, at most one per 30 s per window.
- **`absorbed_L`** = Σ sign·(p_last(t+L) − p_last(t−3)) / Σ |ΔFV|, for L = 2, 4, 6 and 30 s. TEST reference values: 15%, 62%, 84%, 95%.
- **`pickoff_usd`** and **`pickoff_pnl_per_usd`:** taker fills (`role = 'taker'`, direction = the jump) 1–10 s after an event, and their realized PnL per $.
- **`mispriced_share_θ`** (θ = 0.05, 0.20): share of taker notional executed at least θ better than the same-second FV_cal. TEST reference: 13–14% at 0.05, 0.7–1.7% at 0.20.
- Store as a small daily table and alert on trends. For example, absorbed_4 falling below 40% means the market got slower.

### P6. Wallet profile (daily; rolling 30 days and all-time; per horizon)

- **Activity:** volume, maker share, number of markets.
- **PnL:** gross PnL on resolved markets (`Σ cash + up·Σ tok1`), `fee_est` (from P7) and `pnl_net`.
- **Style scores:**
  - `pickoff_share` = pickoff_usd / taker notional;
  - `extreme_share` = share of volume at p1 ≤ 0.1 or ≥ 0.9;
  - `late_share` = share of volume in the last 10% of the window or after it.
- **Labels:**

  | label | condition |
  |---|---|
  | latency taker | pickoff_share ≥ 0.08 and taker notional ≥ $100k |
  | late-certainty bot | extreme_share ≥ 0.9 and ≥ 1,000 markets |
  | maker bot | maker share ≥ 0.8 and ≥ 1,000 markets |

### P7. Fee model and monitor

Taker fee per $ of notional, where pt is the traded token's price clamped to [0, 1]:

| regime | when | fee |
|---|---|---|
| none | before the start date | 0 |
| A | from the start date: 15m 2026-01-07, 5m launch, 1h/4h 2026-03-06 | `0.25·(pt(1−pt))²` |
| B | from 2026-03-31 | `0.0722·(1 − pt)` |

- **Monitor daily** with the full-exit residual method of `11_fees.py` (median R/B over each curve, zero-residual share). It detects a regime change within a day.
- **Replace the model later.** V2 `OrderFilled` events carry `fee`; once the chain pipeline stores it, use it directly.

### P8. Signal (research only)

`stale_quote(θ = 0.20)` fires when, at second t, the price of the last taker-buy (or taker-sell) fill is at least θ inside FV_cal and the fill is at most 30 s old.
- Report it together with its trailing 30-day realized PnL per $ (P5 method).
- Do not present it as a strategy: TEST PnL vanishes at ≥ 6 s latency and is decaying.

### API (read-only)

| endpoint | returns |
|---|---|
| `GET /api/updown/live` | active windows: asset, horizon, t_rem, FV_cal, p_last, age, gap, flags |
| `GET /api/updown/windows/<condition_id>` | 1 s FV/market series, events, outcome, feed-proxy agreement |
| `GET /api/updown/efficiency?asset=&horizon=&from=&to=` | the P5 daily table |
| `GET /api/updown/wallets/<address>` | the P6 profile and labels |
| `GET /api/updown/fees` | the current fee regime and the daily residual monitor |

## 11. Reproduce

`sh research/crypto_updown/run_all.sh` (run from the repository root; every step caches and resumes).

Scripts 01–11 run in `polyscanner-research` containers (2 DuckDB threads, 8 GB) and write `results/*.csv`.

**Pruned after the run** (disk budget):

| cache | size | contents | regenerate with | needed by |
|---|---|---|---|---|
| `cache/fills/` | 6.0 GB | 743M fills | `03_tape.py` (≈ 1.5 h, one tape pass) | steps 09, 11 |
| `cache/sec/` | 1.5 GB | per-second aggregates | `05_panel.py` (≈ 30 min) | steps 07, 10 |

**Kept (about 1.3 GB):**
- `cache/binance/` (0.9 GB; regenerate with `02_binance.py`);
- `markets.parquet`, `market_stats.parquet`, `panel.parquet`;
- `q2_events.parquet`, `q5_trades.parquet`;
- the wallet aggregates `wallet_ph`, `wallet_role`, `wallet_fees`, `wallet_pickoff`.

With these, steps 04, 06, 08 and 09 rerun without the tape.
