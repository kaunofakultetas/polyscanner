# FINDINGS — Favorites v2: is buying the near-certain side profitable after the real fee schedule, at real fills?

Study `research/favorites_v2/`.

- **Data.**
  - V1 tape (`trades_v`, 2022-11-21 → 2026-04-28): 746.7M maker fills, 210.1M market-seconds.
  - V2 chain tape (`trades_v2`, 2026-04-28 → 2026-10-10): 533.7M maker fills, 144.3M market-seconds, with the fee of every fill.
  - `markets_v2`: exact on-chain resolution times, from 2026-04-02 on.
- **Periods.**
  - DESIGN = V1a (before 2025-07-01), V1b (→ the 2026-04-28 switch), V2d (switch → 2026-06-20; resolved before 07-01).
  - TEST = V2 triggers 2026-07-01 → 09-30, markets resolved by 2026-10-10 16:00 UTC. Touched once (2026-10-11, 16:49–17:23 UTC).
- **Statistics.** All CIs are 95%, clustered by event: the catalog event, else the neg-risk market, else category × resolution hour; up/down by window end. Category × resolution-day clusters are the conservative check. The SE is floored at the fair-price null SE.
- **Returns** are per $1 staked, held to the chain resolution: r = win / (q·(1+φ)) − 1, where win = 1 / 0 / 0.5 (a [1,1] payout counts as 0.5).

## Executive summary
1. **No rule is profitable after costs.**
   - Design: 316 cells scanned → 0 non-up/down and 4 up/down cells passed (all four are one phenomenon, the post-close up/down window).
   - Test: all 4 registered rules fail. U1 (5m, after the close, 0.97–0.99): −0.51% [−0.98, −0.03] per trade on 2,802 fills / 2,421 windows.
   - All 9 out-of-sample diagnostics are ≤ 0.
2. **The real V2 fee is θ · shares · p · (1−p), i.e. θ·(1−p) per $ of notional.** Makers pay ~0 (1e-5 of notional).
   - θ by category: 0.03 sports / other, 0.04 politics, 0.04→0.05 economics (mid-June), 0.05 weather / culture, 0.07 crypto_other and every up/down window.
   - Sports and "other" rose to 0.05 in the week of 2026-07-13. The average taker rate went from 1.02% (design months) to 1.46% (test months).
   - Pooled non-up/down BUY fee: 0.75% at 0.70–0.80, 0.22% at 0.90–0.95, 0.07% at 0.97–0.99, 0.01% at ≥0.99. Near certainty the fee is not what kills the trade.
3. **The favorite–longshot premium is real at the mid and smaller than the spread** (first-passage triggers, pooled design, zero fee; per price bin):

   | bought at | at the signal mid | at the last traded ask | at the real fill |
   |---|---|---|---|
   | 0.70–0.80 | +1.8% | −2.7% | −2.3% |
   | 0.90–0.95 | +0.7% | −1.1% | −1.2% |
   | ≥0.99 | +0.18% | +0.15% | −0.16% |

4. **Q1, favorites 0.70–0.95** (net, design):
   - First passage: −3.0% to −1.4% per $, every bin significant.
   - The calibration study's own E−24h anchor at real fills: −1.3% [−3.5, +1.0] to +0.2% [−1.1, +1.5].
   - Test: E−24h at 0.90–0.95 −0.3% [−2.2, +1.5]; first passage at 0.90–0.95 −1.19% [−1.42, −0.96]; first passage at 0.70–0.80 −2.55% [−3.02, −2.09].
5. **Q2, the certainty discount 0.95–1.0** (pooled design, net): first passage −0.87% / −0.61% / −0.18% (by bin: 0.95–0.97 / 0.97–0.99 / ≥0.99). The best variant, "stable for 30 min", is −0.33% / −0.15% / −0.07% [−0.14, 0.00].
   - The best category cell was sports, stable, 0.97–0.99: +0.26% [−0.01, +0.53] in design (V2d +0.03%). Out of sample it was −0.23% [−0.75, +0.29].
   - Pooled "stable, ≥0.99" was −0.11% [−0.23, 0.00] out of sample.
6. **Lock-up.**
   - Near-certain entries hold capital a median 3.6–13 h (p90 11–69 h; sports ~3 h).
   - Return per day of locked capital is ≤ 0 in every pooled near-certain cell.
   - Only the up/down post-close window has tiny lock-ups (median 22 s), and it did not survive the test.
7. **Capacity is real but every dollar of it lost on average.**
   - Per trigger: a median $200–480 of taker buys within +1c of the entry in the first hour.
   - Summed over all triggers in V2d: $0.25–2.2M/day per near-certain cell.
   - Up/down post-close: ~$60k/day of such flow in total; median $245 per window; only 11–18% of triggers get any fill.
8. **The tail.** When a ≥0.95 favorite loses, it is a reversal the market had already priced before resolution (last mid < 0.5) in 96.7% of 4,583 design losers and 97.2% of 2,192 test losers.
   - 50/50 voids are ~1.0–1.4% of losers: tennis retirements and esports forfeits, a −48% hit at 0.97.
   - True resolution surprises are 0.35–0.5%.
   - No dispute-driven loss was identified.
9. **The discount, described ex post** (time to resolution, USD-weighted, net of fee):
   - At 0.995–1 the token earns +0.06–0.15% per $ at any horizon in V2d, on $1.8–4M/day of flow, and about 0 in the test.
   - Winners bought *after* the on-chain resolution earn a riskless +0.09% [0.08, 0.10]: $343k/day in V2d, ~$1.7k/day in the test.
   - The last hour before resolution, roughly the UMA-proposal window, is positive: 0.990–0.995 +0.50% [0.15, 0.85] in V2d; 0.97–0.99 +0.82% [0.32, 1.31] in the test.
   - That hour is the only untested pocket: the proposal is on chain but not in our data.
10. **Two measurement traps, handled.**
    - (a) Token-weighted VWAPs inherit stale asks swept far below fair: 2.6–8.7% of fills land more than 5c under the signal and carry the entire positive raw mean (up/down post-close raw +11.2% vs floored +0.82%). Fills are therefore floored at signal − 5c.
    - (b) A no-loss bucket makes the clustered SE ≈ 0 (crypto_other ≥0.99 at E−24h: 734 trades, 0 losses, "+0.29% [0.27, 0.31]"). Floored at the fair-price null SE it is [−0.11, +0.69].

## 1. Data and sample
- **Market table** (`01_markets.py`): 2.68M markets, the union of the V1 catalog and markets_v2. Categories are identical to the production rules (171 empty). win1 agrees in all 725,546 markets that have both sources.
  - The exact resolution time exists only for resolutions from 2026-04-02 on. Earlier V1 lock-ups are not reported.
  - Chain-discovered V2 markets carry no slug, event or catalog end. The *knowable* scheduled end is the up/down window end, else the catalog end_date, else the date written in the question (weather, crypto_other, economics: 121k + 118k + 1.7k markets).
  - V2 sports markets have no scheduled end at all.
- **Tapes** (`02_tape.py`): one row per market-second of maker fills, split by the taker's side.
  - V1: 850,451 markets. V2: 1,746,509 markets.
  - V2 keeps only blocks from the switch on, so the two tapes are read as one continuous tape without double counting.
- **Design triggers (non-up/down).** 3.64M: V1a 0.33M, V1b 2.46M, V2d 0.85M. Only 1.39M (38%) got a taker buy within 2 minutes.
- **Censoring.** Triggers on markets without a usable resolution by the period edge are excluded and counted:

  | condition | design | test |
  |---|---|---|
  | first passage | 1.5% | 2.1% |
  | stable 30 min | 2.4% | 3.8% |
  | after the scheduled end | 0.25% | 3.7% |
  | E−24h anchor | 0.1% | ~0 |
  | up/down | 0% | 0% |

## 2. Methods
- **Signal.** The point-in-time two-sided mid: (last ask VWAP + last bid VWAP) / 2, each at most 30 min old (60 s for up/down). The favorite is the token with mid ≥ 0.5.
- **Rules** are first-passage triggers (one position per market and rule).
  - Bins: 0.70–0.80, 0.80–0.85, 0.85–0.90, 0.90–0.95, 0.95–0.97, 0.97–0.99, ≥0.99.
  - Non-up/down conditions:
    - `first`;
    - `stable30`: nothing traded below the bin edge − 3c since the last fill at or before s − 30 min;
    - `pre_end24`: within 24 h before the scheduled end;
    - `after_end`: at or after the scheduled end;
    - `at_e24`: the calibration study's fixed E−24h anchor.
  - Up/down conditions: `last60` (the final minute before the close) and `after_end` (after the close, before the resolution).
  - Groups: 7 categories + pooled non-up/down; up/down per window + pooled.
- **Fill** (only fills after the trigger second s are used):
  - Primary: the taker-buy VWAP of the token over (s, s+120 s] (up/down: 15 s), floored at signal − 5c.
  - Variants: raw VWAP; optimistic bound (drop trades filled below the floor); next fill (within 1 h / 60 s); 5-min VWAP (60 s); 2c and 10c floors.
  - Triggers with no fill are not traded. Their win-minus-signal gap was *not* worse than that of the filled triggers (0.70–0.80: +0.7 pp unfilled vs +2.3 pp filled; ≥0.97: +0.2–0.3 pp vs +0.05 pp), so dropping them does not flatter the results.
- **Fee.** The design months' measured schedule per category × 1c price bin (taker BUY), charged in every era. The zero-fee return is shown too, since V1 mostly charged none. The test is charged its own months' schedule (sensitivity: the design schedule).
- **Capacity.** USD of taker buys of the token within +1c of the entry in the first hour (up/down: 5 min), per trigger and summed per calendar day.
- **Return per day of locked capital** = Σ r / Σ lock-up days on the exact resolution-time subset, with a clustered ratio CI.
- **Selection** (fixed in `05_design.candidates` before any V2 number was seen), all of:
  - pooled design CI lower bound > 0 under both clusterings, with ≥ 100 clusters;
  - r > 0 in V2d with ≥ 30 clusters;
  - r > 0 in every V1 half that has ≥ 30 clusters;
  - next-fill and 5-min variants > 0.

## 3. The V2 fee schedule (design months; `fee_*.csv`)
- fee / (tokens·p·(1−p)) is flat in price for every group, i.e. θ is a constant:
  - sports and other 0.03 (0.05 from 2026-07-13);
  - politics 0.04;
  - economics 0.04 (0.05 from mid-June);
  - weather and culture 0.05;
  - crypto_other and all up/down windows 0.07.
- Takers: 97% of fills charged. Makers: 0.6–1.4% of fills charged, rate 1e-5. Fee-free markets carry ~0% of USD.
- Taker BUY fee per $ by price band:

  | price band | pooled non-up/down | sports | up/down 5m |
  |---|---|---|---|
  | 0.00–0.10 | 2.91% | 2.89% | 6.67% |
  | 0.50–0.70 | 1.24% | 1.25% | 2.94% |
  | 0.70–0.80 | 0.75% | 0.77% | 1.79% |
  | 0.80–0.90 | 0.45% | 0.48% | 1.08% |
  | 0.90–0.95 | 0.22% | 0.24% | 0.55% |
  | 0.95–0.97 | 0.13% | 0.13% | 0.30% |
  | 0.97–0.99 | 0.07% | 0.07% | 0.15% |
  | 0.99–1.00 | 0.01% | 0.01% | 0.08% |

## 4. Where the premium goes (`design_decomposition.csv`; pooled non-up/down, design, first passage)

| bin | triggers | at the mid, all | at the last ask, all | fills | real fill, zero fee | real fill + fee |
|---|---|---|---|---|---|---|
| 0.70–0.80 | 237,249 | +1.83% | −2.73% | 95,169 | −2.31% | −3.01% |
| 0.80–0.85 | 202,057 | +1.39% | −1.73% | 98,256 | −1.83% | −2.32% |
| 0.85–0.90 | 209,265 | +1.16% | −1.40% | 103,614 | −1.41% | −1.76% |
| 0.90–0.95 | 221,515 | +0.69% | −1.06% | 108,062 | −1.21% | −1.43% |
| 0.95–0.97 | 178,616 | +0.41% | −0.62% | 86,569 | −0.75% | −0.87% |
| 0.97–0.99 | 241,388 | +0.21% | −0.15% | 86,915 | −0.54% | −0.61% |
| ≥0.99 | 347,894 | +0.18% | +0.15% | 76,708 | −0.16% | −0.18% |

The test is the same story: at the mid +2.5% … +0.18%, at the real fill + fee −2.55% … −0.28%.

## 5. Q1 — favorites 0.70–0.95 (pooled non-up/down, net of the V2 fee, design)

| condition | 0.70–0.80 | 0.80–0.85 | 0.85–0.90 | 0.90–0.95 |
|---|---|---|---|---|
| first | −3.01% [−3.37, −2.65] | −2.32% [−2.60, −2.03] | −1.76% [−1.99, −1.53] | −1.43% [−1.60, −1.25] |
| E−24h anchor | −1.25% [−3.49, +0.99] | −0.71% [−3.47, +2.05] | −0.77% [−2.84, +1.30] | +0.22% [−1.08, +1.52] |
| stable30 | −1.86% [−2.37, −1.35] | −0.82% [−1.32, −0.33] | −0.64% [−1.06, −0.23] | −0.59% [−0.88, −0.30] |
| pre_end24 | −2.68% [−3.33, −2.04] | −2.62% [−3.16, −2.08] | −1.86% [−2.29, −1.43] | −1.52% [−1.85, −1.19] |
| after_end | −3.85% [−4.35, −3.34] | −2.84% [−3.27, −2.42] | −2.35% [−2.71, −2.00] | −1.85% [−2.13, −1.57] |

- **V2d alone matches** (e.g. first passage: −2.62% at 0.70–0.80, −1.30% at 0.90–0.95), so the new fee regime did not open an edge.
- **Categories.** No category cell passes. The few positive ones are small E−24h cells, e.g. sports 0.80–0.85 +8.0% [2.1, 14.0] on 219 trades with 24 V2d clusters. That is within noise for 280 cells.

## 6. Q2 — the certainty discount 0.95–1.0

**Pooled design, net:**

| condition | 0.95–0.97 | 0.97–0.99 | ≥0.99 |
|---|---|---|---|
| first | −0.87% [−1.01, −0.73] | −0.61% [−0.72, −0.50] | −0.18% [−0.24, −0.12] |
| stable30 | −0.33% [−0.56, −0.10] | −0.15% [−0.30, −0.01] | −0.07% [−0.14, +0.00] |
| after_end | −1.04% [−1.26, −0.81] | −0.79% [−0.96, −0.62] | −0.20% [−0.29, −0.11] |
| E−24h anchor | +0.48% [−0.71, +1.67] | −0.13% [−0.73, +0.47] | +0.14% [−0.10, +0.39] |
| pre_end24 | −0.83% [−1.09, −0.57] | −0.54% [−0.72, −0.36] | −0.16% [−0.25, −0.07] |

**Lock-up, capacity and return per day (V2d, exact resolution times).** "Capacity" is USD/day within +1c of the entry in the first hour, summed over triggers; the median per trigger is in brackets.

| condition | lock-up median (p90) | capacity per day (median per trigger) | return per day of locked capital |
|---|---|---|---|
| first | 3.7 / 3.8 / 5.1 h (31 / 38 / 43 h) | $2.2M / $2.2M / $1.9M ($465 / $478 / $348) | −1.5% / −0.8% / −0.18% |
| stable30 | ~13 h (59–69 h) | $0.35M / $0.45M / $0.63M ($217 / $277 / $269) | −0.5% / −0.2% / 0.0% |
| after_end | ~3.6 h (11–13 h) | $0.57M / $0.72M / $0.74M | −2.8% / −2.3% / −1.0% |

**Best category cells (design → test):**
- Sports, stable, 0.97–0.99: +0.26% [−0.01, +0.53] on 6,878 trades. It is negative in V1a (−0.54%) and +0.03% in V2d. Test D6: −0.23% [−0.75, +0.29].
- Sports, stable, ≥0.99: +0.07% [−0.05, +0.19]; V2d −0.11%.
- crypto_other, E−24h, ≥0.99: +0.29% [−0.11, +0.69] (0 losses in 734 trades).
- Weather ≥0.99: about 0 in all conditions.

## 7. Up/down (a separate universe)
- **Final minute before the close — the stale-price trap reproduced.** Design: 5m −1.33% [−1.49, −1.18], −0.66% [−0.77, −0.54], −1.04% [−1.31, −0.76] (0.95–0.97 / 0.97–0.99 / ≥0.99); 15m −1.1% / −0.6% / −0.5%; 1h −1.2% / −0.7% / −0.3%. Test 5m: −1.07%, −0.58%, −1.14%.
- **After the close, outcome fixed, resolution pending** (median 22 s, p90 54 s; design):

  | cell | design net r | V1b | V2d | fills / clusters |
  |---|---|---|---|---|
  | 5m, 0.95–0.97 | +0.66% [0.33, 0.99] | +0.59% | +0.79% | 8,783 / 6,852 |
  | 5m, 0.97–0.99 | +0.82% [0.58, 1.07] | +0.70% | +1.06% | 13,517 / 9,220 |
  | 5m, ≥0.99 | +0.45% [0.05, 0.86] | −0.02% (fails) | | 3,430 |
  | 15m, 0.97–0.99 | +0.24% [−0.09, 0.57] | | | |
  | all windows, 0.95–0.97 | +0.34% [0.07, 0.61] | | | |
  | all windows, 0.97–0.99 | +0.53% [0.34, 0.72] | | | |

  - The fill rate is only 17.5%.
  - The 5m 0.97–0.99 cell's other variants: 2c floor +0.41%, next fill +0.80%, raw +11.2% (windfalls).
  - Capacity in V2d: $62k/day in total, median $245 per window.
- **Registered test** (fee 0.07·(1−p) in both periods):

  | rule | net r [CI] | detail |
  |---|---|---|
  | U1 — 5m, 0.97–0.99 | −0.51% [−0.98, −0.03] | 25,916 triggers, 10.8% filled, mean price 0.987 (design 0.980), loss rate 1.61% (design 1.05%); next fill −0.49%; Bonferroni CI [−1.11, +0.10] |
  | U2 — 5m, 0.95–0.97 | −0.28% [−0.87, +0.30] | |
  | U3 — all windows, 0.97–0.99 | −0.63% [−1.08, −0.17] | |
  | U4 — all windows, 0.95–0.97 | −0.33% [−0.87, +0.21] | |

  Entry prices rose and losses rose: the post-close discount was competed away in July–September. This is the same latency race the crypto_updown study found decaying.

## 8. The tail — why near-certain favorites lose (`summary_losers.csv`, `test_losers.csv`)
- **Design: 4,583 distinct losers among 0.95–1.0 entries.**
  - 4,432 (96.7%) were reversals the market priced before resolution (its last mid < 0.5): late goals, comebacks, in-play events.
  - 47 (1.0%) were 50/50 voids: tennis retirements on O/U and set-handicap markets, esports forfeits.
  - 16 (0.35%) were surprises, priced ≥0.9 until resolution: e.g. a 0.999 weather "Panama City 24°C or below" that resolved No, college-football stat props, exact-score markets.
- **Test: 2,192 losers** — 97.2% reversals / 1.4% voids / 0.5% surprises.
- **Loss rates** run 0.4–1.7% at 0.97–1.0, against prices that imply 1–3%. The losses are priced risk, not a hidden premium.
- **Disputes**: none identified. Long lock-ups in politics/culture are scheduled resolutions, not disputes.

## 9. The discount described ex post (`anatomy_*.csv`; every taker buy at ≥0.90 by time left to resolution — NOT a rule)
- **V2d, non-up/down:**
  - 0.995–1: +0.08% [−0.00, 0.17] at 1–3 h ($1.8M/day); +0.13% [0.07, 0.19] at 6–24 h ($4.1M/day); +0.08% [0.03, 0.13] at 10 min–1 h.
  - Bought after the on-chain resolution: +0.09% [0.08, 0.10], $343k/day.
  - 0.990–0.995 in the last hour: +0.50% [0.15, 0.85] ($102k/day).
  - 0.97–0.99: lost share 1.7–2.9%, returns −1.2% … +0.1% (CIs include 0).
- **Test, non-up/down:**
  - 0.97–0.99 in the last hour: +0.82% [0.32, 1.31] ($0.8M/day), but −0.7% to −1.1% at 1–24 h.
  - 0.995–1: about 0. After-resolution flow is only ~$1.7k/day.
- **Up/down 5m in the last minute** (after the close): +0.17% [−0.06, 0.40] in V2d on $1.05M/day; −0.13% [−0.51, +0.26] in the test.

## 10. Pre-registration, multiple testing, robustness
- **Scanned in design:** 280 non-up/down cells (8 groups × 7 bins × 5 conditions) + 36 up/down cells = 316, with 9 return variants each (selection on the primary only).
- **Registered:** 4 rules (U1–U4, nested; Bonferroni over 4 reported), plus 9 diagnostics.
- **Pass bar, per rule:** CI lower bound > 0 (null-SE floor), ≥ 50 clusters, next-fill mean > 0. Result: 0 / 4 pass.
- **Full descriptive test scan:** 1 of 272 non-up/down cells (25 trades) and 0 of 30 up/down cells have a CI above zero. That is fewer than the ~7 expected by chance.
- **Robustness:**
  - Every conclusion holds under the 2c / 10c floors, the next-fill and 5-min variants, the zero-fee view, and category × day clusters.
  - The only variant that ever turns positive is the raw VWAP, which is driven by windfall fills.
  - The no-fill check, the censoring counts and the fee change are reported above.

## 11. Limitations
- **Resolution time** is exact only from 2026-04-02, so V1 lock-ups are missing; return per day rests on V2.
- **No order book.** Fills are inferred from subsequent taker buys: the 5c floor assumes no stale-order windfalls, and a missing fill means no trade.
- **Scheduled end** is unknown for V2 sports markets; the question-date parse is approximate.
- **UMA proposal / dispute events are not in the data**, so the post-proposal hour — the one positive ex-post pocket — could not be tested without look-ahead.
- **V1 50/50 resolutions before April 2026** cannot be identified (catalog 0.5/0.5 mixes void and unresolved), which makes V1 slightly optimistic.
- **The test is three months, one regime** (fees rose mid-July).

## 12. Production spec
- **P1 — Exact fee model** (replaces the decile averages in `analytics/fees.py`).
  - Formula: fee = θ_m · token_amount · p · (1 − p); per $ notional θ_m·(1−p).
  - Estimate θ_m per market as the median over its taker fills of fee / (token_amount · price · (1 − price)), with the category default otherwise. θ changes over time (sports 0.03 → 0.05 on 2026-07-13), so refresh daily.
  - Why: the 0.9–1.0 decile currently mixes 0.30% (at 0.90) with 0.01% (at 0.99).
- **P2 — Optional information panel: the certainty-discount anatomy.**
  - Nightly; trailing 30 days.
  - Per category × price bin (0.95 / 0.97 / 0.99 / 0.995) × time-to-resolution bucket, from `trades` (role = 'maker') joined to `polyscanner_marketresolution.resolved_at`: taker USD, payoff, return per $ net of P1, lost share, USD/day.
  - Endpoint: `GET /api/research/certainty_discount`. Informational, not a signal.
- **P3 — Strategy status: nothing to deploy.**
  - The one follow-up worth data work: ingest UMA OptimisticOracle ProposePrice / DisputePrice events, so that "after the proposal, before liveness ends" becomes a knowable trigger. Then test it the same way (it is the only pocket with a positive ex-post return: +0.5–0.8% in the last hour).

## 13. Reproduce
From `/home/aula/apps/polyscanner`, each script in order:

```
sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" polyscanner-research python3 /research/favorites_v2/<script> [args]
```

| step | runtime |
|---|---|
| `01_markets.py` | 2 min |
| `02_tape.py v1` | 29 min on the loaded host |
| `02_tape.py v2` | 10 min |
| `03_fees.py` | 6 min |
| `04_triggers.py design` | 16 min |
| `04b_updown.py design` | 2 min |
| `04c_anatomy.py design` | 2 min |
| `05_design.py` | 4 min |
| `06_test.py` with `-e FAV_TOUCH_TEST=1` | 34 min; run once. It re-measures fees on the test months and runs 04 / 04b / 04c in test mode itself. |
| `07_summary.py` | < 1 min; reads only `results/` |

`FAV_TRIG_TAG` keeps exploratory trigger runs apart from the real ones.
