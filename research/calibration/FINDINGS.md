# Calibration — is Polymarket's price a calibrated probability, and where is it systematically wrong?

Study `research/calibration/`. Data: the clean V1 tape (`trades_v`, role = maker, 2022-11-21 → 2026-04-28) and `markets_v` resolutions. All CIs are 95%, clustered by event (a sports game carries 5.4 correlated markets on average; a neg-risk event's markets share one winner). "pp" = probability points. "pit" = the point-in-time two-sided mid defined in §2.

## Executive summary

1. **To first order the price is a calibrated probability.** Pooled non-up/down markets, priced 24 h before the scheduled end (E−24h, knowable in advance): Brier 0.119 [0.118, 0.120] vs 0.200 for the base rate (skill 0.40), bias-corrected ECE 0.9 pp [0.8, 1.0], 153,850 markets / 43,227 events. Forecasts sharpen toward the stop without losing calibration. On a balanced panel of 60,767 markets, Brier falls 0.105 (7 d before the last trade) → 0.080 (24 h) → 0.015 (1 h), while ECE stays at 0.3–1.8 pp.
2. **Measure the price at a point in time, from both sides.**
   - Stale or one-sided last fills make prices look over-confident: slope b = 0.90 [0.89, 0.92] at E−24h.
   - Window-averaged prices look under-confident wherever the price moves inside the window: b = 1.78 in the last hour.
   - On the pit mid the pooled E−24h slope is **1.04 [1.01, 1.07]**, intercept −0.03 [−0.07, 0.01]: a mild favorite–longshot bias, nothing more.
3. **Favorite–longshot bias** (pit, E−24h, per $1 before costs):
   - Tokens bought at 5–10c return −21% [−36, −7] (answer1) and −35% [−61, −8] (answer2).
   - Favorites earn +1.6% to +3.5%: answer2 at 0.80–0.85 +3.5% [1.2, 5.8]; answer1 at 0.90–0.95 +2.8% [0.7, 4.9].
   - Volume-weighted over all maker fills of resolved markets, takers buying at 5–10c lose 31–43% per $; buying answer1 at 0.90–0.95 earns +2.6% [1.5, 3.6].
4. **Where it lives.**
   - Biased (pit slope): weather 1.09–1.13, culture 1.16, economics 1.19 (mid-life), "other" 1.09–1.15.
   - Near calibrated: sports 1.02, politics 0.97–1.03, crypto_other 1.03–1.04.
   - Flat across ex-ante liquidity: b 1.01–1.07 from under $1k to over $1M traded before t.
   - Sorting by lifetime volume fakes a steep gradient (1.40 → 0.76), because volume after the snapshot selects surprises.
5. **"Yes" is overpriced in binary Yes/No markets.**
   - mean(p1 − win1) = +1.8 pp [1.4, 2.3] at E−24h (34,827 markets; +2.1 pp [1.1, 3.0] on pit); politics +3.8 pp [2.2, 5.4].
   - About 0 in neg-risk multi-outcome markets (+0.4 pp), Over/Under, team-name and Up/Down markets.
   - Anchored on the last trade (T−24h) it flips to −1.9 pp: last-trade anchors use future information.
6. **Crypto up/down.** Late in the window prices are too timid: pit slope at 90% elapsed is 1.09 (5m), 1.11 (15m), 1.20 (1h), 1.30 (4h). The gap is under 1 pp (15m: favorites win 0.6 pp more than their pit mid), which is below spread plus fee. Window-averaged prices overstate it (1.18–1.37).
7. **Being arbitraged away?**
   - Pooled: no. Pit slope 1.01 (≤ 2025H1) → 1.05 (≥ 2025H2), z = 0.9.
   - Shrinking pockets: crypto_other mid-life slope 1.24 → 1.00 (z = −3.6); up/down 15m late-window slope −0.35 per year (z = −6.3).
   - Weather is going the other way: 0.88 → 1.14 (z = 2.5).
8. **No pre-registered rule.**
   - Strict split (select before 2025-07-01, test 2025-07-01 → 2026-04-12, touched once): 668 cells, **0 pass**. The bar: t ≥ 3 with a null-SE floor, ≥ 2% net of a 1% fee plus the measured half-spread, positive in both train halves.
   - The exploratory t ≥ 2 set (2 rules) returns +3.8% [−1.7, 9.2] per trade out of sample (1,678 trades).
   - Its politics rule ("E−24h: buy No at 20–30c") made +50% [2, 98] on 154 trades, but 66% of those trades saw $0 of taker buying in the next hour.
9. **Up/down "buy the late favorite" (6 rules, secondary split at 2026-02-01) is a stale-price mirage.**
   - +2.1% [1.2, 3.0] per trade with the registered fill (pre-window VWAP plus half-spread).
   - At the ask actually traded within about 2 s: +0.7% [−0.2, 1.7] gross, −0.3% [−1.2, 0.7] after a 1% fee, −1.3% [−2.2, −0.3] after 2% (12,185 trades).
   - Best single rule (1h markets, last 6 min, buy the Down favorite at 0.60–0.95): +1.6% [−0.7, 4.0] after a 1% fee at real fills.
10. **Bottom line.** Calibration errors are real but small (1–2 pp). They concentrate in retail categories, in answer1 of binary markets, and in the last hour or minutes before resolution. None is a capacity-meaningful edge after 1–2% taker costs. Caveats: resolutions end 2026-04-13 (catalog snapshot), last-trade anchors use future information, and fees are assumed (the tape has no fee column).

## 1. Data and sample

- **Tape.** One pass over `trades_v` (01): 746,743,725 maker fills → 210,090,186 (market, second) rows, with fills split by which side the taker took; 850,451 traded markets. Snapshot values were recomputed from `trades_v` in a 2023 week and a dense March 2026 day (02b): max relative error 1.1e-7.
- **Used: 703,978 resolved markets.**
  - Outside up/down, 494,001: sports 336,139 · other 53,972 · crypto_other 46,636 · weather 25,051 · politics 17,995 · culture 10,823 · economics 3,385.
  - Crypto up/down, 209,977: 5m 88,349 · 15m 80,768 · 1h 31,442 · 4h 4,612 · 1d 4,606 · other 200.
- **Right edge 2026-04-13 (sample edge).** `markets.parquet` resolutions stop before the tape does. ≥ 97% of markets whose last trade falls in a week up to 04-06 are resolved, 34% in the week of 04-13, 0% after. Markets whose last trade is at or after the edge are dropped (139.7k traded markets); keeping them would keep only the fast resolvers. This supersedes the "3 days before cutover" rule.
- **Resolved share** among markets traded before the edge: 98.3–100% per category. Unresolved (50/50 or near-0/1 payouts) are excluded.
- **Up/down window label.** `markets_v.updown_horizon` only parses `-updown-<h>-` slugs. These come back NULL there and are labelled here (`ud_h`):

  | slug / question pattern | count | label |
  |---|---|---|
  | `up-or-down-15m-<epoch>` (Sep–Oct 2025) | 5.1k | 15m |
  | hourly candles ("Bitcoin Up or Down - June 7, 7 PM ET") | 35.4k | 1h |
  | "Up or Down on <date>?" | 5.3k | 1d |

  45.7k 5m markets ending Dec 2025–Jan 2026 are resolved but have **zero fills** on the tape (excluded).
- **Stop time vs `end_date`** (on schedule = within ±1 day / early / late):

  | category | on schedule | early | late |
  |---|---|---|---|
  | sports | 79% | 20% | 2% |
  | other | 49% | 40% | 12% |
  | politics | 41% | 25% | 34% |
  | crypto_other | 91% | 8% | 1% |
  | weather | 94% | 4% | 2% |

  Early stoppers resolve differently (other: win1 17% early vs 24% on schedule).

## 2. Methods

- **Price.** p1 = token1-equivalent price of a maker fill. Only `role='maker'` rows are used (one per maker fill at the maker's limit price).
  - An "ask" fill is a maker short token1, i.e. the taker bought token1-equivalent; a "bid" fill is the reverse.
- **Anchors t, with window w:**

  | family | t | w | knowable at t? |
  |---|---|---|---|
  | T1h, T6h, T24h, T3d, T7d | last trade − h | 1 h | no (last trade is future information) |
  | L10 … L90 | first fill + f·life | 5% of life | no |
  | E0, E1h … E7d | end_date − h | 1 h | **yes** |
  | W100/W50/W20/W10 (up/down) | window end − f·H | 0.1·H | **yes** |

  Rows are kept only if first fill < t ≤ last trade.
- **Four price constructions**, compared on identical rows:
  - *any* — window VWAP [t−w, t), else the last fill
  - *window mid* — (ask VWAP + bid VWAP) / 2
  - *pit* — (last ask fill + last bid fill before t) / 2, both inside the window
  - *last fill*

  Bid/ask bounce flattens slopes. Averaging a moving price steepens them: conditional on a window average, the endpoint lies further out (for Brownian motion, E[B₁|∫B] = 1.5·∫B). pit has neither problem, but needs two-sided trading, i.e. a liquid subset: 16–19% of non-up/down snapshots, ~83% of late up/down windows.
- **Statistics.**
  - CR1 sandwich, clustered by event.
  - ECE over 24 price bins, bias-corrected via a Poisson bootstrap over events (200 replicates).
  - Murphy decomposition of the Brier score (reliability, resolution, uncertainty).
  - Logistic recalibration logit P(win1) = a + b·logit(p1), fitted in numpy with clustered covariance. b > 1: prices too timid (favorite–longshot bias). a < 0: token1 overpriced at 0.5.
  - Return of buying a token at price q: win/q − 1 per $1.

## 3. Q1 — calibration by horizon

**Pooled non-up/down.** Skill = Brier skill vs the base rate.

| anchor | knowable? | price | n markets | Brier | skill | ECE_bc | slope b [CI] | intercept a |
|---|---|---|---|---|---|---|---|---|
| E−24h | yes | any | 153,850 | 0.119 | 0.40 | 0.9 pp | 0.905 [0.892, 0.918] | −0.10 |
| E−24h | yes | pit | 24,193 | 0.126 | 0.41 | 0.9 pp [0.6, 1.3] | **1.040 [1.009, 1.071]** | −0.03 [−0.07, 0.01] |
| E−7d | yes | any | 64,783 | 0.140 | 0.35 | 1.9 pp | 0.839 [0.821, 0.857] | −0.13 |
| E−7d | yes | pit | 13,439 | 0.173 | 0.29 | 0.4 pp | 1.022 [0.979, 1.064] | −0.03 |
| T−7d | no | any | 60,767 | 0.105 | 0.41 | 1.8 pp | 0.815 [0.797, 0.833] | −0.16 |
| T−24h | no | any | 214,660 | 0.117 | 0.43 | 0.6 pp | 0.902 [0.891, 0.913] | −0.07 |
| T−24h | no | pit | 38,864 | 0.138 | 0.39 | 0.5 pp | 1.047 [1.021, 1.073] | +0.03 |
| T−1h | no | any | 385,545 | 0.054 | 0.76 | 1.5 pp | 1.099 [1.085, 1.112] | −0.16 |
| T−1h | no | pit | 93,384 | 0.057 | 0.77 | 2.7 pp | 1.389 [1.359, 1.418] | −0.18 |
| L50 | no | pit | 86,090 | 0.142 | 0.36 | 0.8 pp | 1.050 [1.032, 1.067] | −0.02 |

**Balanced panel** (60,767 markets priced at all five T-anchors, full-coverage price):

| anchor | Brier | skill | ECE | slope |
|---|---|---|---|---|
| T−7d | 0.105 | 0.41 | 1.8 pp | 0.81 |
| T−3d | 0.091 | 0.49 | 1.1 | 0.89 |
| T−24h | 0.080 | 0.55 | 0.6 | 0.92 |
| T−6h | 0.068 | 0.62 | 0.3 | 0.99 |
| T−1h | 0.015 | 0.92 | 1.2 | 1.16 |

**Price-construction ladder** (slope b on identical two-sided rows):

| scope · anchor (n) | last fill | pit | window VWAP | window mid |
|---|---|---|---|---|
| pooled E−24h (24,193) | 1.016 | 1.040 | 1.041 | 1.043 |
| pooled T−24h (38,864) | 1.011 | 1.047 | 1.050 | 1.053 |
| pooled T−1h (93,384) | 1.013 | 1.389 | 1.677 | 1.779 |
| up/down 15m W10 (59,491) | 1.061 | 1.111 | 1.206 | 1.229 |
| up/down 1h W10 (22,278) | 1.149 | 1.195 | 1.332 | 1.350 |

**Categories at E−24h (pit):**

| category | n | Brier | skill | b [CI] |
|---|---|---|---|---|
| sports | 6,514 | 0.202 | 0.18 | 1.02 [0.95, 1.08] |
| politics | 1,344 | 0.112 | 0.48 | 0.97 [0.85, 1.09] |
| crypto_other | 5,805 | 0.095 | 0.58 | 1.04 [0.99, 1.10] |
| weather | 6,375 | 0.102 | 0.27 | 1.09 [1.01, 1.18] |
| culture | 1,583 | 0.082 | 0.48 | 1.16 [1.02, 1.29] |
| economics | 381 | 0.101 | 0.59 | 1.14 [0.91, 1.37] |
| other | 2,191 | 0.100 | 0.52 | 1.00 [0.90, 1.10] |

At mid-life (L50, pit, more rows): weather 1.13 [1.07, 1.19], other 1.09 [1.05, 1.14], economics 1.19 [1.07, 1.31], sports 1.02 [0.99, 1.06], politics 1.03 [0.98, 1.08].

**Up/down (pit, window-relative anchors):**

| window | W50 b | W20 b | W10 b [CI] | W10 Brier / skill | n at W10 |
|---|---|---|---|---|---|
| 5m | 1.05 | 1.06 | 1.085 [1.068, 1.102] | 0.092 / 0.63 | 61,974 |
| 15m | 1.08 | 1.11 | 1.111 [1.092, 1.130] | 0.071 / 0.72 | 59,491 |
| 1h | 1.10 | 1.13 | 1.195 [1.161, 1.229] | 0.066 / 0.74 | 22,278 |
| 4h | 1.14 | 1.20 | 1.300 [1.200, 1.401] | 0.077 / 0.69 | 3,032 |
| 1d | 0.93 | 1.08 | 1.089 [1.014, 1.164] | 0.097 / 0.61 | 2,915 |

Intercepts ≈ 0; 15m is −0.02 to −0.04 (Up slightly rich).

**Stop type** (T−24h, full-coverage price):
- On schedule, 70% of markets: b 0.92.
- Early, 22%: b 0.92, a +0.08 (token1 underpriced — the look-ahead of the T anchor).
- Late, 8%: b 0.74, a −0.46 (markets still trading a day past end_date overprice token1).

## 4. Q2 — favorite–longshot bias and price levels

Return per $1 before costs, pooled non-up/down, E−24h, pit price:

| bought at | answer1 (token1) | answer2 (token2) |
|---|---|---|
| 0.01–0.02 | −24% [−63, +14] | −75% [−124, −27] |
| 0.05–0.10 | −21% [−36, −7] | −35% [−61, −8] |
| 0.15–0.20 | −16% [−27, −5] | +9% [−13, +30] |
| 0.20–0.25 | −3% [−13, +7] | +19% [0, +38] |
| 0.80–0.85 | −2% [−6, +3] | +3.5% [1.2, 5.8] |
| 0.90–0.95 | +2.8% [0.7, 4.9] | +1.6% [0.5, 2.8] |
| 0.98–0.99 | +1.1% [0.3, 1.8] | +0.3% [−0.3, 0.9] |

- Longshots on both sides below ~20c are overpriced. Favorites at 0.80–0.95 are underpriced.
- Between 15c and 25c answer1 loses while answer2 gains: the Yes tilt (§7).

**Binary vs neg-risk** (window mid, E−24h):
- Binary: answer1 at 10–15c −28% [−51, −4]; answer2 at 5–10c −52% [−77, −26]; answer1 at 0.90–0.95 +3.8% [1.7, 5.9]; answer2 at 0.85–0.90 +4.1% [0.8, 7.3].
- Neg-risk: "Yes" at 5–10c −24% [−40, −8]; "No" at 0.90–0.95 +1.6% [0.3, 2.9].
- Slopes are equal (binary 1.057 ± 0.025, neg-risk 1.061 ± 0.024).

**Volume-weighted taker returns** (all maker fills of resolved markets, per $ the taker paid):

| bought at | answer1 | answer2 |
|---|---|---|
| < 1c | −91% [−96, −86] | −77% [−86, −67] |
| 2–5c | | −50% [−73, −27] |
| 5–10c | −31% [−48, −14] | −43% [−57, −29] |
| 0.90–0.95 | +2.6% [1.5, 3.6] | |
| 0.99+ | +0.19% [0.13, 0.24] | +0.20% [0.16, 0.25] |

Takers buy the favorite. In Yes/No markets, 7.3% of taker $ at p1 5–10c buys Yes; at the mirror price (p1 90–95c), 6.4% buys No.

## 5. Q3 — heterogeneity and time

- **Liquidity** (pit, E−24h slopes):

  | tier | < $1k | $1k–10k | $10k–100k | $100k–1M | > $1M |
  |---|---|---|---|---|---|
  | ex-ante (USD traded before t) | 1.01 ± 0.03 | 1.05 ± 0.03 | 1.07 ± 0.03 | 1.01 ± 0.06 | 1.03 ± 0.13 |
  | lifetime (ex post) | 1.40 | 1.28 | 0.99 | 0.98 | 0.76 |

  No gradient ex-ante. The lifetime gradient is an artifact of selection on the outcome (surprises draw post-snapshot volume). Never condition on lifetime volume.
- **Age at snapshot** (window mid, E−24h): < 1d 1.05, 1–7d 1.04, 7–30d 1.03, 30d+ 1.06 — flat.
- **Neg-risk vs binary:** equal (§4).
- **Time (pit):**
  - Pooled E−24h: 1.01 (≤ 2025H1, n = 3,402) → 1.05 (≥ 2025H2, n = 20,766), difference +0.04 (SE 0.04); quarterly trend +0.03/yr (z = 0.8). Not shrinking.
  - crypto_other mid-life: 1.24 → 1.00 (z = −3.6; trend −0.26/yr, z = −3.3). Arbitraged away.
  - Weather mid-life: 0.88 → 1.14 (z = 2.5). Emerging as volume grew.
  - Up/down 15m W20: −0.35/yr (z = −6.3). 1d W50: −0.55/yr (z = −2.7). 1h W20: stable (+0.07/yr, z = 1.2).
  - Pre-2025 history is thin: pooled pit E−24h has 1,320 markets in 2024 and 2,082 in 2025H1.

## 6. Q4 — tradable rules (strict time split, test touched once)

**Protocol.**
- Decision anchors knowable in advance only: E−7d/3d/24h/6h for non-up/down, W100/50/20/10 for up/down. The market must still be trading at t, with a price at most 6 h old.
- Signal s = pre-window VWAP. Buy token1 at q = s or token2 at q = 1 − s.
- Fill at q + h, where h = train-only median of (ask VWAP − bid VWAP)/2 per group × price bin, floored at half a tick. Taker fee f: r = win/(q+h) − 1 − f.
- Grid: group × anchor × token × 12 price bins, q ∈ [0.02, 0.98).
- Selection on train with f = 1%:
  - n ≥ 100 markets, ≥ 50 events.
  - t ≥ 3, with t = mean / max(clustered SE, null SE). The null SE is the spread of returns if the token won exactly at break-even; without it, a no-loss favorite bucket shows t ≈ 25.
  - Mean ≥ 2%, positive in both train halves; adjacent bins merged.
  - One position per market (earliest anchor).
- Rules frozen 2026-09-27 21:50 UTC, before the single test run (`CALIB_TOUCH_TEST=1`).

**Families.**
- **main:** train = resolved before 2025-07-01; test = decisions 2025-07-01 → 2026-04-12.
- **main_relaxed:** same split with t ≥ 2. Exploratory, registered after the strict scan came back empty and before any test look.
- **updown:** secondary split, train resolved before 2026-02-01, test 2026-02-01 → 2026-04-12. The 5m/15m/4h markets have no pre-2025-07 history.
- Cells scanned: 668 (main) + 668 (main_relaxed) + 374 (updown).

**Results.** "Registered" = pre-registered fill; "real fill" = next traded ask of that token (median 2–3 s after t). Per-rule rows are the rule's trades inside the one-position-per-market portfolio.

| set | train n, net @1% | test registered @1% | test real fill @1% |
|---|---|---|---|
| main (strict) | 0 rules | — | — |
| main_relaxed portfolio | 657, +15.0% [5.7, 24.3] | 1,678, +3.8% [−1.7, 9.2] | 794 with a fill, −1.1% [−6.4, 4.3] |
| · politics E−24h, buy No [0.20, 0.30) | 195, +37.6% [8.5, 66.7] | 154, +50.2% [2.4, 98.0] | 52, +13.5% [−42.8, 69.8] |
| · sports E−7d, buy token2 [0.70, 0.80) | 462, +5.5% [0.6, 10.3] | 1,524, −0.9% [−3.9, 2.0] | 742, −2.1% [−6.2, 2.0] |
| updown portfolio | 19,318, +5.2% [4.5, 5.9] | 12,185, +2.1% [1.2, 3.0] | 11,400, −0.3% [−1.2, 0.7] |
| · 15m W10, buy Down [0.60, 0.90) | | 1,785, +4.5% [1.9, 7.0] | −1.9% [−4.6, 0.9] |
| · 15m W20, buy Down [0.60, 0.90) | | 6,879, +0.9% [−0.3, 2.2] | −0.6% [−1.9, 0.8] |
| · 1h W10, buy Up [0.70, 0.95) | | 834, +4.0% [1.5, 6.5] | +0.5% [−2.0, 2.9] |
| · 1h W10, buy Down [0.60, 0.95) | | 1,657, +4.5% [2.4, 6.6] | **+1.6% [−0.7, 4.0]** |
| · 1h W20, buy Up [0.70, 0.80) | | 430, +3.1% [−1.9, 8.2] | +3.3% [−2.3, 8.9] |
| · 1h W20, buy Up [0.90, 0.95) | | 600, −0.7% [−2.8, 1.3] | −0.9% [−2.8, 1.1] |

**Up/down portfolio detail** ($1 per trade):
- Registered fill: PnL $260, max drawdown $35, annualized daily Sharpe 7.9.
- Real fill: PnL −$30, max drawdown $113.
- Capacity: median $1,085 of taker buying of the same token in [t, t+0.1H).
- Cost grid (registered fill), mean net per trade:

  | half-spread h \ fee | 0% | 1% | 2% |
  |---|---|---|---|
  | 0.5c | +3.7% | +2.7% | +1.7% |
  | 2c | +1.8% | +0.8% | −0.2% |

  Post-window VWAP fill: −3.6% at 1%.
- In train, the real-fill return was already only +1.6% [0.9, 2.3] at 1%. The "edge" came from the up-to-0.1·H-stale signal price.

**Politics rule:** 66% of its trades saw zero taker buying in the next hour. Capacity-limited sizing (min($1k, 20% of that volume)) makes $390 in 9 months.

Charts: `results/fig_equity.png` (registered vs real fill).

## 7. Q5 — the answer1 ("Yes") bias

mean(p1 − win1); positive means answer1 is overpriced.

| markets | E−24h any | E−24h pit | L50 any | T−24h pit (look-ahead) |
|---|---|---|---|---|
| binary Yes/No | **+1.84 pp [1.42, 2.25]** (34,827) | +2.05 [1.14, 2.97] (5,614) | +1.17 [0.89, 1.45] | −1.86 [−2.80, −0.92] |
| neg-risk Yes/No | +0.38 [0.31, 0.45] (80,732) | +0.23 [−0.13, 0.58] | +1.06 [1.00, 1.13] | +0.26 [−0.04, 0.56] |
| Over/Under | −0.98 [−2.07, 0.10] | — | +0.24 [−0.12, 0.61] | +0.68 [−2.15, 3.51] |
| team names (binary) | +0.49 [−0.08, 1.07] | +0.15 [−1.34, 1.64] | +0.63 [0.38, 0.89] | +0.28 [−0.69, 1.24] |

Binary Yes/No by category (E−24h, full coverage):

| category | mean(p1 − win1) |
|---|---|
| politics | +3.84 pp [2.24, 5.44] |
| economics | +2.81 [0.87, 4.75] |
| other | +1.69 [1.06, 2.33] |
| crypto_other | +1.08 [0.59, 1.56] |
| sports | +1.06 [−0.48, 2.60] |

**Up/Down.** Calibration intercepts ≈ 0. Taker Up-buyers underperform Down-buyers at 45–55c by 1–4 pp in 15m, 1h and 4h markets (not in 5m). This fits an optimism tilt, but also the 2025–26 downtrend; the two can't be separated here.

## 8. Robustness checks

- Cache self-check: snapshot values recomputed from `trades_v` agree to ≤ 1.1e-7.
- Four price constructions on identical rows (§3).
- Balanced vs unbalanced horizon panels; stop-type split.
- All CIs clustered by event.
- Ex-ante vs lifetime liquidity (§5).
- Rerunning the selection reproduces the rules and all scanned cells identically.
- Execution variants: registered fill, flat half-spreads 0–2c, post-window VWAP, previous ask, next ask.

## 9. Limitations

- **Resolution time is unobserved.** T- and L-anchors use future information; tradable conclusions rest on E- and W-anchors only.
- **Catalog edge.** The sample ends 2026-04-13; unresolved markets (50/50, near-0/1 payouts) are excluded.
- **No fee column, no order book.** Spreads are proxied from traded ask/bid VWAPs; fees are assumed at 1–2%.
- **pit covers a liquid subset** of non-up/down snapshots (16–19%).
- **Thin pre-2025 history.** Only 236 main-family cells have ≥ 100 train markets.
- **Short up/down test.** 10 weeks, one regime.
- **Multiple testing.** 1,710 cells scanned; the main_relaxed family is exploratory.
- **Missing 5m data.** 45.7k 5m markets (Dec 2025–Jan 2026) have no fills.

## 10. Production spec

Written against `trades` (columns `time, block_number, tx_hash, log_index, address, role, direction, usd_amount, token_amount, price, condition_id, nonusdc_side, market_id, event_id`), `polyscanner_marketresolution` (`payout_numerators`, `winning_index`, `resolved_at`, `source`) and `polyscanner_market` (`slug`, `question`, `neg_risk`, `raw_data->>'end_date'`).

**P0. Shared expressions.**

```sql
p1             := CASE WHEN nonusdc_side = 'token1' THEN price ELSE 1 - price END
-- maker row whose taker bought token1-equivalent ("ask" fill):
taker_bought_1 := NOT ((direction = 'BUY') = (nonusdc_side = 'token1'))
-- NULL = split payout: skip the market
win1           := CASE r.winning_index WHEN 0 THEN 1.0 WHEN 1 THEN 0.0 END
-- resolution time: r.resolved_at when r.source = 'chain', else the market's last maker fill
```

Use `role = 'maker'` rows only for any market-level price or volume.

**P1. `snapshot(condition_id, t, w)` — the price at a decision time.**

```sql
WITH f AS (
    SELECT time, token_amount AS tok, p1, taker_bought_1
    FROM trades
    WHERE condition_id = :cid AND role = 'maker' AND time >= :t - :w AND time < :t
), s AS (
    SELECT taker_bought_1, max(time) AS last_t FROM f GROUP BY 1
), last_side AS (
    SELECT f.taker_bought_1, sum(p1 * tok) / sum(tok) AS p
    FROM f JOIN s USING (taker_bought_1)
    WHERE f.time = s.last_t
    GROUP BY 1
)
SELECT
    -- p_pit is NULL unless both taker sides traded in [t-w, t)
    ((SELECT p FROM last_side WHERE taker_bought_1)
      + (SELECT p FROM last_side WHERE NOT taker_bought_1)) / 2       AS p_pit,
    ((SELECT p FROM last_side WHERE taker_bought_1)
      - (SELECT p FROM last_side WHERE NOT taker_bought_1)) / 2       AS half_spread_obs,
    (SELECT sum(p1 * tok) / nullif(sum(tok), 0) FROM f)                AS p_vwap;
```

- Defaults: w = 1 h at E-anchors; w = 0.1·H for up/down windows of length H.
- A price older than 6 h is treated as no price.
- **Never use the last trade or a window average as the forecast.**

**P2. Calibration monitor** (daily 00:30 UTC; trailing 90 d and 365 d windows).
- **Universe:** resolved markets whose resolution time falls in the window.
- **Anchors:** E−24h and E−7d (end = `raw_data->>'end_date'`). Up/down: W50/W20/W10, with H from the slug (5m/15m/1h/4h; the `up-or-down-15m-<epoch>` pattern; hourly candles "…-<N>(am|pm)-et" → 1h; "up or down on" → 1d). Keep an anchor only if first fill < t ≤ last fill.
- **Price:** p_pit from P1; report coverage.
- **Groups:** `research_common.CATEGORY_SQL` category × neg_risk; up/down by H.
- **Metrics:** n, events, Brier, base-rate Brier, skill, log-loss, ECE (24 bins: 1c/1c/3c at the tails, 5c in the body; bootstrap bias-corrected), recalibration a and b with clustered SEs, curve (24 bins: n, mean p, realized, CI).
- **Tables:** `calibration_stats(asof, grp, anchor, window_days, n, n_events, brier, brier_clim, logloss, ece_bc, a, a_se, b, b_se)` and `calibration_curve(asof, grp, anchor, window_days, bin, n, p_mean, y_mean, y_lo, y_hi)`.
- **API:** `GET /api/calibration?group=&anchor=&window=`.
- **Alert:** |b − 1| > 3·b_se or ECE_bc > 2 pp with n ≥ 1,000.

**P3. Recalibrated probability per live market.**
- p_adj = σ(a_g + b_g · logit(p_pit)), using the latest 365-day P2 fit for the market's group at the nearest anchor.
- Expose on `/api/markets/<cid>`: `p_pit`, `p_adj`, `edge1 = p_adj − p_pit`, `half_spread_obs`, and `actionable = |edge1| > half_spread_obs + 0.01 (fee) + 0.01`.
- Current fits (E−24h, pit, 2022-11 → 2026-04):

  | group | a | b |
  |---|---|---|
  | pooled non-up/down | −0.031 | 1.040 |
  | sports | −0.002 | 1.015 |
  | politics | −0.167 | 0.972 |
  | crypto_other | −0.097 | 1.044 |
  | weather | +0.066 | 1.094 |
  | culture | +0.124 | 1.156 |
  | economics | −0.071 | 1.144 |
  | other | −0.148 | 1.002 |

  Up/down at W10: 5m (−0.011, 1.085), 15m (−0.041, 1.111), 1h (−0.012, 1.195), 4h (−0.058, 1.300), 1d (−0.021, 1.089).
- **Also fit and expose a separate intercept for binary Yes/No markets** (≈ −1.8 to −2.1 pp at E−24h; politics ≈ −3.8 pp).
- Expected edges are mostly below costs. This is an **information** feature, not a trading signal.

**P4. Data-quality flags.**
- Label the up/down window with the P2 slug rules (`markets_v.updown_horizon` misses ~42k markets).
- Treat catalog resolutions after 2026-04-13 as missing until chain resolutions land.
- Flag resolved markets with zero fills (45.7k 5m markets, Dec 2025–Jan 2026).
- Never tier markets by lifetime volume in any bias statistic; use USD traded before t.

**P5. Strategy status.** Nothing to deploy. Optional monitors, paper-trade only:
- Daily PnL of "buy the W10 favorite at 0.60–0.95" per up/down window, measured at the **next traded ask**. Alert if the 30-day mean after a 1% fee is > 0 with t > 3.
- Politics "E−24h buy No at 20–30c" watch list, carrying next-hour taker USD as a capacity figure.

## 11. Reproduce

Run from `/home/aula/apps/polyscanner`, each script in order:

```
sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp -e OMP_NUM_THREADS=1 \
  -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
  polyscanner-research python3 /research/calibration/<script>
```

| script | what | runtime (loaded host) |
|---|---|---|
| 01_build_tape.py | the one heavy pass | 63 min |
| 02_build_snapshots.py | snapshots + price bins | 88 min |
| 02b_check_snapshots.py | cache self-check | 4 min |
| 02c_point_prices.py | point-in-time prices | 7 min |
| 03_calibration.py | Q1 | 21 min |
| 04_bias.py | Q2, Q3, Q5 | 18 min |
| 05_strategy.py | selection only; add `-e CALIB_TOUCH_TEST=1` for the one test run | 1.5 min |
| 05b_execution.py | real-fill re-pricing | 8 min |
| 07_summary.py | summary tables | < 1 min |
| 06_charts.py | figures | < 1 min |

- Smoke mode (first months of tape only): `-e CALIB_CACHE=/research/calibration/cache/smoke -e CALIB_MAX_BLOCK=48000000 -e CALIB_RESULTS=/research/calibration/cache/smoke/results`.
- Caches: `cache/` (3.7 GB, gitignored).
- Results: `results/` — calib_*, sample_stop_summary, flb_returns, het_slope, trend, yes_bias, trade_flb(_all), taker_flow, strategy_*, summary_* (.csv) and fig_* (.png); 7.7 MB.
