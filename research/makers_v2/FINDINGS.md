# FINDINGS — makers_v2: where does the maker side earn on Polymarket, after adverse selection?

Study `research/makers_v2/`.

**Data**
- V1 tape `trades_v`, 2022-11-21 → 2026-04-28.
- V2 chain tape `trades_v2`, 2026-04-28 → 2026-10-10, which has the fee and the taker of every maker fill.
- Markets: `markets_v` ∪ `markets_v2`.

**Periods**
- Design: V1 plus V2 up to 2026-07-01 ("V2d").
- Test: V2 maker fills 2026-07-01 → 10-01, in markets resolved by 2026-10-10. Pre-registered and touched once.

**Units**
- "Per $" means per $ of the maker's position: tokens × the price of the token the maker ends up long. A BUY of No and a SELL of Yes at the same price count as the same position.
- "c" means cents per token.
- CIs are 95% and clustered by event. The default is the empirical clustered CI. The "floored" CI also floors the variance by a fair-price null; it is reported where it changes a conclusion.

## Verdict

**1. The maker side as a whole does not earn after adverse selection in the current regime.**
- Makers do capture a real spread:
  - non-updown markets: effective half-spread +1.1% to +1.5% per $ (0.6–0.8c per token);
  - crypto up/down: about +3.1% to +3.3% (1.5–1.6c).
- Adverse selection takes almost all of it within an hour: −0.9% to −1.4% per $ non-updown, about −3% in up/down.
- Held to resolution, all non-updown maker fills returned:
  - V1b (2025-07 → switch): +0.36% per $ [+0.13, +0.59];
  - V2d: −0.16% [−0.94, +0.62];
  - test: −0.22% [−0.77, +0.33].
- Up/down makers: +0.09% to +0.22% per $, not significant.

**2. Where maker profit exists, it is skill, not a segment-wide premium.**
- The V1 "market_maker" archetype earns +0.3% to +0.5% per $ in every period.
- In up/down, the top quintile of makers persists out of sample (H1 and H2 pass). In non-updown markets it does not (H1 and H2 fail).
- The resting orders of everyone outside the top ~100 makers lose: −0.45% (V2d) and −0.51% (test) per $.
- Makers lose 3.5–4.5% per $ to informed takers and earn 1.0–1.4% per $ from retail takers.

**3. Two segments survived the one-shot test.** 5 of 8 registered rules passed, all 5 also at the Bonferroni level.
- **(a) Cheap-side stub quotes in brand-new non-updown markets (R1–R4).** These are bids at 0–10c, or asks at 90–100c, in a market's first hour.
  - Test return: +86% to +318% per $ of a tiny position, about $24k/day of maker PnL market-wide.
  - A post-test audit shows 56% of that PnL is between related wallets: wallets created in the same minute, or pairs that are each other's maker and taker.
  - The unrelated ("clean") part is about $11k/day in the test (R1/R2/R4 clean: +54% to +187% per $, CIs above 0), but only about $1.4k/day in V2d.
  - It is a lumpy windfall from naive or erroneous taker orders in the first 10 minutes of new, mostly sports, markets. About 100 incumbent wallets already take 87% of it.
- **(b) Up/down 5-minute windows, favorite band .90–.95, prior-24h volume $10k–100k (R5).**
  - Test: +1.02% per $ [+0.41, +1.64], about $5k/day.
  - It is positive only behind the touch: top-of-book fills lose −0.57%; 2nd-level fills earn +1.44% and 3rd-level-or-deeper +5.79%.
  - It decays month by month: Jul +1.58%, Aug +0.46%, Sep +0.61%.
  - The top 100 makers earn more than the whole band's PnL; the rest lose.

**4. Neither segment can be operated from this host.**
- The CLOB API is blocked on this network, so orders cannot be placed or cancelled.
- The chain tape we see lags 10–15 s.
- Both results rest on the selection assumption, and a newcomer at the touch would get a worse mix of fills.
- The biggest real, unrelated-wallet maker edge found is about $11k/day across all incumbents combined. It is not a newcomer's business without queue priority.

## Executive summary

1. **Scale and fees (V2d).**
   - Maker notional: $107M/day raw ($140M/day of position) in non-updown markets; up/down $17.6M/day.
   - Makers pay 1–4×10⁻⁵ of notional.
   - Takers pay 0.77% (non-updown, BUY 1.06%) and 1.89% (up/down); test months 1.16–1.39% and 2.0%.
   - θ (fee per $ = θ·(1−p)): sports moved 0.03 → 0.05 between design and test; politics 0.04; up/down and crypto_other 0.07.
   - The whole taker-fee pool equals 0.75% (non-updown) and 1.9% (up/down) of maker notional. That is the upper bound on any fee-funded maker rebate; rebates and liquidity rewards are off-tape and unmeasured.
2. **Decomposition, non-updown, design pooled (V1 + V2d).**
   - Effective half-spread +1.07% (0.57c/token).
   - Realized spread: +0.42% at +1 min, +0.24% at +5 min, +0.10% at +1 h, +0.10% at +1 day.
   - Adverse selection at +1 h: −0.92%. Resolution: +0.19% [−0.05, +0.43].
   - V2d: half-spread 1.11%, +1 h −0.25%, resolution −0.16%.
   - Test: half-spread 1.49% (0.78c), +1 h −0.03%, resolution −0.22%.
   - Up/down: half-spread 3.0–3.3%, adverse selection at +1 h −2.9% to −3.2%.
3. **Where makers lose.**
   - The last 1–3 h before resolution: −1.06% [−1.71, −0.41] (design), −2.49% [−4.14, −0.85] (V2d).
   - Sports after the catalog start (in play): −0.49% [−0.97, −0.02].
   - Fills right after the mid moved ≥ 2c against the maker in the prior minute: −2.0% [−3.7, −0.3] (V2d; half-spread 5.6%, but −5.8% adverse selection within a minute).
   - Bursts (fills ≤ 2 s after the previous one) and fills ≥ $10k.
   - Top-of-book fills in up/down: −0.74% [−0.90, −0.57].
4. **Where makers earn.**
   - Being long the favorite (q .80–.99) in up/down: +0.7% to +2.7% per $ in design, V2d and test.
   - Sports 6–24 h before the start: +2.12% [+0.51, +3.72] (design).
   - Deeper levels of multi-level sweeps: up/down 3rd+ level +4.50% [+3.50, +5.50].
5. **Counterparty (V2), makers' return per $ against each taker type.**
   - Against takers with informedness t ≥ 2 (3.5–4.9% of maker $): −3.52% [−5.64, −1.40] (V2d), −4.47% [−5.44, −3.49] (test).
   - Against pro-trader takers: −1.19% (V2d), −1.01% (test).
   - Against active retail: +0.95% [+0.40, +1.49] (V2d), +1.40% [+0.44, +2.36] (test).
   - Against casual takers: +0.5% / +1.1%.
   - V2d in $: makers gave $8.6M to informed takers and $24.1M to pro traders, and took $11.2M from active retail.
6. **Who earns it.**
   - The top 100 makers hold 43% of maker $; the Gini of maker $ is 0.985.
   - Non-updown makers in aggregate: +$41.8M (+0.51%) in 2025H2 and +$35.5M (+0.27%) in 2026 Jan–Apr (V1, fee-free); −$11.6M (−0.16%) in V2d; −$15.6M (−0.22%) in the test.
   - The V1 market_maker archetype is positive every period: +0.49% [0.32, 0.66], +0.36% [0.22, 0.49], +0.32% [0.07, 0.56].
   - New-in-V2 makers: −1.09%.
7. **Persistence.**
   - Rank correlation of per-wallet maker returns between consecutive periods: 0.09–0.20, all CIs above 0.
   - Registered Q2 hypotheses: pass for up/down (top quintile +1.38% [0.69, 2.07] at resolution; +1.47% [0.84, 2.11] at +1 h); fail for non-updown (−1.56% [−4.32, +1.20]).
8. **Q3 scan.**
   - 8,528 design cells (5 price views × 14 universes × 8 filter dimensions) → 210 candidates → 8 registered rules.
   - Test: R1–R5 pass, R6–R8 fail.
   - Replaying the whole scan on the test window: 171 of 8,160 cells (2.1%) clear the bar, 112 of them in up/down.
9. **R1–R4 audit.**
   - Test PnL by outcome: winning fills +$3.21M (2.5% of fills), losing fills −$1.00M, 50-50 voids +$0.03M.
   - Timing: 89% of the PnL comes in the first 10 minutes after a market's first fill. Sports carries $1.93M of the $2.24M.
   - Takers: the top 10 supply 50% of it; wallets first seen in V2 supply most.
   - Related wallets: sibling/self pairs 15%, reciprocal pairs 41%, clean 44%.
10. **Operations.** Either segment needs:
    - real-time discovery of new markets (or a Binance feed for up/down);
    - order placement and cancellation in seconds (sub-second for up/down), with quotes resting behind the touch in up/down;
    - access to the CLOB API, which this network blocks.

## 1. Data and methods

**Tape**
- V1: 558.0M rows. These are every maker and taker fill of the non-updown markets, plus a 1-in-8 hash sample of up/down markets: 328.9M maker fills, $24.64B raw notional, and 226.2M taker fills. The taker fills are used only for informedness.
- V2: 231.2M maker fills ($14.70B), no missing counterparty.
- Each era also carries the other era's maker fills within 2 days of the switch, as reference prices only.
- Engine output reconciles with the tape: 328,922,669 V1 fills and $24.6446B, against 328,922,681 on the tape.

**References (no order book)**
- Per market and second: the ask is the token-VWAP of maker fills where the maker went short token1; the bid is the same for maker-long fills.
- mid(T) = (last ask + last bid)/2, each at most 30 min old (60 s for up/down). The traders-study "last price" markout is kept alongside.
- Per fill:
  - es = long1·(mid(t−1 s) − p1), the effective half-spread;
  - rs_h = long1·(mid(t+h) − p1) for h = 1 min, 5 min, 1 h, 1 day; the payoff is used once the market has resolved;
  - as_h = rs_h − es, the adverse selection;
  - rr = long1·(payoff − p1) − fee, the fill's exact PnL contribution if held to resolution.
- es and rs are measured on fills that have both mids: coverage is 70–80% of $ at the pre-fill mid and about 58–67% at +1 h.

**Resolution and censoring**
- Payoff 1/0, or 0.5 for [1,1] payouts.
- Design resolution metrics use only markets resolved before 07-01, so no market outcome is shared with the test.
- Test: markets resolved by 10-10, covering 95–99% of position $.

**Clusters**
- Clusters are catalog events, else the neg-risk market, else category × resolution hour; for up/down, the window end.
- The null-variance floor is conservative for multi-market events and often 2–10× the empirical SE, so both are given.

**Counterparty (V2)**
- Taker tier as of the fill month comes from a t-score of the taker's earlier +1h markouts across V1 and V2: t = mean·√n/√(var + 0.05²), with ≥ 5 (market, month) observations and ≥ 20 fills.
- Archetype is the traders-study rule cascade on the wallet's V1 history, simplified, as of the switch.

**Selection assumption (Q3)**
- A new maker is assumed to receive the same mix of fills that incumbents received.
- In reality it queues behind them at the touch and gets the remainder. The depth tables below show that top-of-book fills are the worst fills.

## 2. Q1 — spread earned vs adverse selection

### Overview (`q1_overview.csv`, `test_q1_overview.csv`)

| era | universe | position $/day | half-spread (c/token) | rs +1m | rs +5m | rs +1h | rs +1d | as +1h | resolution, net |
|---|---|---|---|---|---|---|---|---|---|
| V1a | non-updown | $14.6M | +0.72% (0.41c) | +0.39% | +0.25% | +0.16% | +0.20% | −0.52% | +0.10% [−0.40, +0.59] |
| V1b | non-updown | $77.3M | +1.25% (0.64c) | +0.51% | +0.33% | +0.21% | +0.20% | −1.01% | +0.36% [+0.13, +0.59] |
| V2d | non-updown | $139.9M | +1.11% (0.59c) | +0.24% | +0.06% | −0.25% | −0.25% | −1.29% | −0.16% [−0.94, +0.62] |
| test | non-updown | $81.8M | +1.49% (0.78c) | +0.18% | — | −0.03% | −0.38% | −1.40% | −0.22% [−0.77, +0.33] |
| design | up/down (×8) | — | +3.04% (1.45c) | +0.14% | +0.29% | +0.20% | +0.28% | −2.90% | +0.22% [−0.01, +0.45] |
| V2d | up/down (×8) | $17.2M | +3.28% (1.61c) | +0.02% | +0.16% | +0.12% | +0.12% | −3.17% | +0.11% [−0.07, +0.29] |
| test | up/down (×8) | $12.5M | +3.12% (1.52c) | −0.04% | — | +0.11% | +0.09% | −3.02% | +0.09% [−0.14, +0.31] |

The traders-study comparison, design non-updown, per raw $: +0.27% at resolution and +0.12% at the +1h last price.

**By category (V2d / test, resolution, net)**

| category | V2d | test |
|---|---|---|
| sports | −0.45% [−1.58, +0.69] | −0.31% [−0.99, +0.37] |
| politics | −0.02% | +0.04% |
| other | +0.80% [−0.46, +2.05] | +0.13% |
| crypto_other | +0.44% [0.00, +0.88] | −0.12% |
| economics | +0.34% [+0.03, +0.64] | +1.17% (n.s.) |
| culture | −0.17% | −0.43% [−0.83, −0.03] |
| weather | −0.28% [−0.50, −0.07] | −0.58% [−0.73, −0.43] |
| up/down 5m | +0.20% [0.00, +0.40] | +0.25% [+0.01, +0.50] |
| up/down 15m | −0.21% | −0.65% [−1.38, +0.09] |

Weather has the widest spread (half-spread 4–5%) but even worse adverse selection (−5% to −6% at +1 h).

### By price q of the token the maker ends up long (`q1_by_price.csv`)
- **Non-updown:** no bucket is consistently positive.
  - q ≥ .99: +0.24% [+0.20, +0.29] (design), +0.14% (V2d), +0.02% (test).
  - q .90–.95: +1.46% [+0.30, +2.61] (design), −2.60% (V2d), +1.50% [+0.08, +2.92] (test).
  - The cheap buckets have half-spreads of 18–86% per $ of a tiny position and very wide CIs.
- **Up/down:** being long the favorite is positive in every period; being long the underdog loses.

  | q | design | V2d | test |
  |---|---|---|---|
  | .80–.90 | +1.52% [+0.57, +2.46] | +2.70% [+1.34, +4.07] | +1.43% [+0.17, +2.68] |
  | .90–.95 | +1.21% [+0.54, +1.89] | +1.83% [+0.85, +2.80] | +1.88% [+1.04, +2.71] |
  | .95–.99 | +0.44% | +0.73% [+0.15, +1.30] | +1.05% [+0.54, +1.56] |
  | < .20 | | −9.4% [−16.7, −2.1] (q .10–.20) | −4% to −16% |

### Time to resolution, scheduled end, in play (non-updown, design; `q1_by_ttr.csv`, `q1_by_tte.csv`, `q1_sports_inplay.csv`)

| time | to the resolution (ex post) | to the scheduled end (ex ante) |
|---|---|---|
| after it | +0.12% [+0.10, +0.15] (fills after the on-chain resolution) | +0.05% |
| < 1 h | +0.33% (<10 min), −0.09% (10 min–1 h) | −0.26% |
| 1–3 h / 1–6 h | **−1.06% [−1.71, −0.41]**; V2d −2.49% [−4.14, −0.85] | +0.22% |
| 3–24 h / 6–24 h | +0.44% [−0.06, +0.95] | **+1.21% [+0.29, +2.12]** |
| 1–7 days | +0.40% [+0.14, +0.67] | +0.58% [+0.24, +0.93] |
| 7–30 days / > 7 days | +0.65% [+0.43, +0.86] | +0.12% |

**Sports**
- In play (after the catalog start, which is the game start): −0.49% [−0.97, −0.02] (design); −1.13% (V2d).
- Pre-game: +0.47% [−0.18, +1.12].
- 6–24 h before the start: +2.12% [+0.51, +3.72].
- V2 sports markets mostly have no catalog start. Their last 3 h before resolution: −1.11% [−2.12, −0.10].

### Market age, liquidity, side
- **Age (V2d, all prices):** < 1 h −0.67% (n.s.), 1–6 h −0.43%, 1–7 days +0.18%. The young-market windfall sits only in the cheap buckets (§4).
- **Prior-24h volume (V2d):** about 0 in every bucket (≥ $1M −1.28%, n.s.). Up/down $10k–100k: +0.22% [+0.01, +0.44].
- **Side, up/down V2d:** makers long Down earned +1.97%, long Up −1.88%. This looks like the period's market direction, i.e. inventory drift, not a structural edge.

### Flow (cube B, V2d; `q1_by_move/gap/size/depth/levels.csv`)

| condition | non-updown, net | up/down, net |
|---|---|---|
| mid moved ≥ 2c against the maker in the prior minute | −2.02% [−3.71, −0.32] (half-spread 5.6%, rs +1h −0.5%) | −1.02% |
| mid flat | +0.06% | +0.09% |
| fill ≤ 2 s after the previous one | −1.51% [−3.35, +0.33] | +0.03% |
| fill 1–10 min after | +0.60% [+0.01, +1.19] | — |
| fill < $10 / ≥ $10k | +0.39% [+0.12, +0.66] / −1.08% | −0.63% / −0.29% |
| top level of the taker's sweep | −0.29% | **−0.74% [−0.90, −0.57]** |
| 2nd level / 3rd+ level | −0.22% / +1.31% | +0.38% / **+4.50% [+3.50, +5.50]** |
| one-level sweep / 3+ levels | −0.21% / +0.07% | −0.54% [−0.75, −0.33] / +1.72% [+1.06, +2.38] |

### Counterparty (V2; `q1_counterparty.csv`, `test_q1_counterparty.csv`)
Makers' return per $ against each taker type, non-updown:

| taker | share of maker $ (V2d) | V2d, resolution | test, resolution | V2d maker PnL |
|---|---|---|---|---|
| informed, t ≥ 2 | 3.5% | **−3.52% [−5.64, −1.40]** | **−4.47% [−5.44, −3.49]** | −$8.6M |
| 0 ≤ t < 2 | 9.0% | −1.37% | −0.96% | −$8.4M |
| −2 < t < 0 | 25.8% | +0.11% | +0.79% [+0.08, +1.51] | +$1.9M |
| t ≤ −2 | 27.1% | −0.17% | +0.13% | −$3.5M |
| new wallet | 26.7% | +0.03% | −1.15% | +$0.6M |
| archetype pro_trader | 27.3% | −1.19% [−2.11, −0.28] | −1.01% [−1.88, −0.14] | −$24.1M |
| archetype active_retail | 19.7% | +0.95% [+0.40, +1.49] | +1.40% [+0.44, +2.36] | +$11.2M |
| archetype casual | 6.4% | +0.52% | +1.10% [+0.13, +2.06] | +$2.1M |

In up/down, makers' return against informed takers is −2.59% [−2.93, −2.25] (V2d) and −2.29% (test). Against HFT bots it is −1.15% and −1.23%; against retail, +1.1% to +2.5%.

## 3. Q2 — who earns it

### Concentration and economics (`q2_concentration.csv`, `test_q2_concentration.csv`)

| period | makers (non-updown) | top 10 / 100 / 1000 share of $ | net PnL | per $ | top 100 by $ | the rest | eligible makers in profit |
|---|---|---|---|---|---|---|---|
| P1 2025H2 | 373k | 8.8% / 32.3% / 65.9% | +$41.8M | +0.51% | +1.05% | +0.27% | 76% |
| P2 2026 Jan–Apr | 504k | 8.7% / 31.7% / 64.5% | +$35.5M | +0.27% | +0.41% | +0.20% | 62% |
| P3 V2d | 266k | 14.0% / 42.7% / 77.2% | −$11.6M | −0.16% | +0.26% | −0.45% | 53% |
| P4 test | 189k | 17.5% / 42.8% / 77.0% | −$15.6M | −0.22% | +0.15% | −0.51% | 49% |

Up/down (sample × 8): V2d +$1.2M, test +$1.0M. The top 100 earn +0.59% and +0.46%; the rest lose −0.35% and −0.30%.

### Top makers ranked ex ante by the previous period's $ (`q2_top_vs_rest.csv`)
- **P2 → P3, non-updown:**
  - top 10: +0.41% [−0.30, +1.13];
  - ranks 101–1000: +0.89% [−0.37, +2.16];
  - the rest: −0.72% [−1.45, +0.01];
  - new makers: −1.18%.
- **Up/down, P2 → P3:**
  - top 10: +0.82% [+0.32, +1.33];
  - ranks 11–100: +0.59% [+0.31, +0.87];
  - the rest: −0.55% [−0.84, −0.26].
- **Test (P3 → P4), up/down:** ranks 11–100 +0.73% [+0.46, +1.00]; new makers −0.69% [−1.37, −0.01].

### Maker archetype (V1 history, as of the switch; `q2_by_archetype.csv`)

| archetype | universe | P1 | P2 | P3 (V2d) |
|---|---|---|---|---|
| market_maker | non-updown | +0.49% [0.32, 0.66] | +0.36% [0.22, 0.49] | +0.32% [0.07, 0.56] |
| market_maker | up/down | +1.10% | +0.29% | +0.26% |
| hft_updown_bot | up/down | +0.99% | +0.62% | +0.38% |
| pro_trader | non-updown | +0.98% [0.39, 1.57] | +0.44% | +0.23% (n.s.) |

Retail, casual and category-specialist makers are negative.

### Persistence (`q2_persistence*.csv`, `test_q2_*.csv`)
- Spearman correlation of per-wallet maker returns:

  | periods | universe | resolution | +1h |
  |---|---|---|---|
  | P2 → P3 | non-updown | 0.10 [0.08, 0.13] | 0.18 [0.15, 0.20] |
  | P2 → P3 | up/down | 0.19 [0.11, 0.27] | 0.20 [0.13, 0.28] |
  | P3 → P4 (test) | non-updown | 0.09 [0.06, 0.12] | 0.14 [0.11, 0.17] |
  | P3 → P4 (test) | up/down | 0.17 [0.07, 0.26] | 0.17 [0.08, 0.26] |

- Registered hypotheses (test):

  | hypothesis | universe | top quintile | bottom quintile | result |
  |---|---|---|---|---|
  | H1 (resolution) | up/down | +1.38% [0.69, 2.07] | −1.15% | pass |
  | H1 (resolution) | non-updown | −1.56% [−4.32, +1.20] | — | fail |
  | H2 (+1h) | up/down | +1.47% [0.84, 2.11] | — | pass |
  | H2 (+1h) | non-updown | +0.06% | — | fail |

- **Conclusion:** returns persist per wallet (skill), strongest in up/down. There is no segment-wide premium for the median resting order.

## 4. Q3 — the systematic maker

### Expectation by two-sided band (both sides of a market whose favorite trades in the band; design pooled; `q3_segments.csv`)

| universe, band | V2d $/day | design, net [empirical CI] | V2d | +1h | days per $ | event SD | inventory ratio |
|---|---|---|---|---|---|---|---|
| non-updown, all | $140M | +0.19% [−0.05, +0.43] | −0.16% | +0.10% | 20.1 | 12.7% | 0.21 |
| non-updown .50–.65 | $29.5M | +0.04% [−0.69, +0.77] | −1.68% | −0.08% | 7.8 | 29.7% | 0.20 |
| non-updown .65–.80 | $17.4M | +0.63% [−0.13, +1.40] | +0.65% | +0.07% | 9.7 | 23.9% | 0.19 |
| non-updown .80–.90 | $12.5M | +0.48% [−0.13, +1.09] | +1.04% | +0.35% | 14.5 | 20.0% | 0.17 |
| non-updown .90–.95 | $9.1M | +0.80% [+0.45, +1.15] | +0.27% | +0.47% | 18.7 | 19.4% | 0.17 |
| non-updown ≥ .95 | $71.3M | +0.07% [−0.19, +0.34] | +0.16% | +0.11% | 26.9 | 4.3% | 0.31 |
| sports .50–.65 | $26.8M | −0.16% [−1.12, +0.80] | −1.99% | −0.12% | 0.49 | 33.8% | 0.25 |
| weather .90–.95 | $0.13M | +1.44% [+0.90, +1.98] | +0.30% | +1.91% | 8.7 | 15.6% | 0.20 |
| up/down, all (×8) | $17.2M | +0.22% [−0.01, +0.45] | +0.11% | +0.20% | 0.049 | 10.6% | 0.13 |
| up/down 5m .50–.65 | $4.0M | −0.18% [−0.49, +0.13] | −0.40% | −0.24% | 0.004 | 12.9% | 0.09 |
| up/down 5m .80–.90 | $1.5M | +0.91% [+0.51, +1.30] | +0.71% | +0.90% | 0.003 | 16.3% | 0.16 |
| up/down 5m .90–.95 | $0.94M | +1.20% [+0.81, +1.58] | +0.91% | +1.20% | 0.002 | 19.9% | 0.22 |
| up/down 15m .90–.95 | $0.21M | +1.17% [+0.38, +1.96] | +0.41% | +1.18% | 0.011 | 23.7% | 0.23 |

The coin-flip band (.50–.65) is where adverse selection concentrates; it is zero or negative everywhere.

### Scan, selection, multiple testing
- **Scan:** 8,528 cells:
  - universe: 7 categories, the non-updown pool, 5 up/down windows, the up/down pool;
  - price: 11 q buckets, 5 two-sided bands, or all;
  - one ex-ante filter: time to scheduled end, age, prior-24h liquidity, side, fill size, activity gap, prior-minute move.
- **Bar (fixed before the scan ran):**
  - pooled design CI lower bound > 0 (floored) with ≥ 100 events;
  - positive in every era with ≥ 30 events, and V2d ≥ 30 events;
  - +1h realized spread > 0, pooled and in V2d;
  - V2d capacity ≥ $1,000 of position per day;
  - then by t-score, at most one rule per (universe, price) and two per universe, K ≤ 8.
- 210 candidates; 8 registered and frozen in the `10_test.py` header at 2026-10-11 23:52 UTC.

### The one-shot test (`test_rules.csv`, `test_rules_by_month.csv`)
Run once, 2026-10-12 00:00–00:54 UTC, on 116.5M test maker fills. Pass bar: CI lower bound > 0 by both the event bootstrap and the floored linearized SE, ≥ 50 events, and +1h realized spread > 0.

| rule | segment | events | position $/day | maker PnL/day | net per $ [bootstrap 95%] | Bonferroni lower | +1h | result |
|---|---|---|---|---|---|---|---|---|
| R1 | sports, q .05–.10, market < 1 h old | 5,190 | $3.8k | $4.2k | +110.7% [73.5, 153.4] | 62.4% | +195% | **pass** |
| R2 | non-updown, q .05–.10, < 1 h | 19,114 | $6.4k | $5.4k | +85.6% [54.5, 122.0] | 45.7% | +157% | **pass** |
| R3 | sports, band .90–.95, < 1 h | 5,670 | $32.0k | $3.4k | +10.8% [6.8, 15.2] | 5.3% | +5.1% | **pass** |
| R4 | non-updown, q < .05, < 1 h | 34,580 | $6.1k | $19.0k | +317.9% [248.7, 392.0] | 222% | +194% | **pass** |
| R5 | up/down 5m, band .90–.95, 24h volume $10k–100k | 2,964 | $512k | $5.2k | +1.02% [0.41, 1.64] | 0.17% | +1.02% | **pass** |
| R6 | up/down 5m, band .80–.90, 2–5 min to close | 13,129 | $691k | $4.2k | +0.61% [−0.13, +1.36] | — | +0.63% | fail |
| R7 | weather, band .90–.95, after a ≥ 2c adverse move | 4,498 | $2.4k | $8 | +0.32% [−4.17, +4.83] | — | +12.3% | fail |
| R8 | up/down (all windows), band .80–.90, 2–5 min to close | 14,797 | $758k | $4.0k | +0.52% [−0.23, +1.27] | — | +0.53% | fail |

**By month (Jul / Aug / Sep)**

| rule | Jul | Aug | Sep |
|---|---|---|---|
| R1 | +40% | +94% | +160% |
| R4 | +297% | +115% | +443% |
| R5 | +1.58% [0.54, 2.60] | +0.46% [−0.55, +1.55] | +0.61% [−0.64, +1.88] |

R1–R4 were much weaker in V2d alone (R1 +33% ± 51%, R2 +62% ± 41%, R4 +36% ± 86%). The design evidence was mostly V1 2025-Q4 – 2026-Q1.

### Post-test audit of R1–R4 (`11_young_audit.py`, `young_*.csv`; descriptive, cannot change the result)
Population: maker long a token < 10c, non-updown, market < 1 h past its first fill.

**Test totals:** 1.09M fills; $1.13M of position → +$2.24M.

| breakdown | finding |
|---|---|
| outcome | winning fills: 27.4k fills, +$3.21M; losing fills: −$1.00M; 50-50 voids: +$0.03M |
| category | sports +$1.93M |
| timing | first 10 minutes: +$1.98M |
| sweep depth | one-level sweeps (the stub is the only liquidity): +$2.09M |
| month | Jul +$0.32M, Aug +$0.35M, Sep +$1.57M (V2d: May +$0.13M, Jun +$0.05M) |
| makers | 7,043 wallets; top 10 = 27% of PnL, top 100 = 87% |
| takers | 22,445 wallets; top 10 = 50%; new-in-V2 wallets supply about $1.7M |
| top markets | tennis "Completed Match" markets, NFL player props, exact margins, first-half totals |

Typical fill: a 1–2c stub filled by a taker who effectively bought the other side at 98–99c in a market that was roughly a coin flip.

**Related wallets (test PnL)**
- self or sibling (first fills < 60 s apart): $0.33M (15%);
- reciprocal pairs (each the other's maker): $0.92M (41%);
- clean: $0.98M (44%), about $10.7k/day. V2d clean: $87k, about $1.4k/day.
- Example: two wallets created in the same second (2026-07-01 14:30:59) were each other's top maker and top taker, about $100k each.

**Clean rule returns**

| rule | test (clean) | V2d (clean) |
|---|---|---|
| R1 | +56.7% [18.4, 110.3] | +0.8% [−31, +45] |
| R2 | +53.6% [19.1, 97.7] | +29.5% [−1.8, +65.8] |
| R4 | +187% [110, 266] | +23.6% [4.6, 46.1] |

### R5 and queue position (cube B depth dimension, up/down 5m band .90–.95, test)

| fill level | share of position $ | net per $ |
|---|---|---|
| top of book | 62% | −0.57% |
| 2nd level | 21% | +1.44% |
| 3rd level or deeper | 17% | +5.79% |

- V2d is the same pattern: −0.39% / +1.27% / +4.94%.
- Related-wallet trading is negligible here (clean PnL equals the total).
- The top 100 makers earn 147% of the band's PnL; the rest lose about $1M (scaled from the sample) per period.
- A newcomer at the touch would lose. The positive average belongs to deep, fast-cancelling incumbents.

## 5. Q4 — what it would take

**(a) Young-market stubs**
- **Quotes:** 1–5c bids on every outcome (equivalently 95–99c asks) of every new non-updown market, especially sports. They must be live before the first takers arrive (most PnL comes within 10 minutes of the first fill), sized small, and pulled after about an hour.
- **Payoff:** lose the stake on about 96% of position $; win 20–50× on the rest. PnL is lumpy: the top 25 markets carry about a third of the test PnL.
- **Inventory and capital:** a few dollars of position per market. The capital is trivial; the competition is not, since about 100 wallets hold 87% and a newcomer must out-price them.
- **Dependence:** on the error-making flow of a concentrated set of takers (top 10 = 50%), half of which looks related-wallet.
- **Needs:** real-time market discovery (chain ConditionPreparation / registration events, or the CLOB market feed) and immediate order placement.

**(b) Up/down 5m favorite band**
- **Quotes:** rest on the favorite side, behind the touch, in windows with moderate volume.
- **Holding:** about 2.6 minutes per $.
- **Requirements:**
  - reprice or cancel on every Binance move inside about 1 s; the crypto_updown study measured stale quotes picked off within 1–2 s of a Binance jump, earning the takers +21% per $;
  - co-located, sub-second order management;
  - capital turnover of minutes.
- **Edge:** about 1% per $ before the off-tape rebate (unknown), decaying.

**Both**
- Need the CLOB API (EIP-712 signed orders, order and book feeds), which is blocked on this network. The chain tape we see is about 10–15 s late, too slow for quote management.

## 6. Robustness, caveats, limitations

- **No order book.**
  - Quotes are inferred from fills (VWAP per side per second, freshness 30 min / 60 s). The mid can be stale in thin markets, and sweeps bias the post-trade ask and bid inward.
  - The resolution return does not depend on mids.
  - Unfilled quotes, cancels and queue position are invisible.
- **Selection assumption.** A new maker gets the incumbents' fill mix; this is optimistic.
- **Off-tape income.** Liquidity rewards and maker rebates are off-tape and unmeasured. The fee pool bounds any fee-funded rebate at 0.75% (non-updown) / 1.9% (up/down) of maker notional.
- **SEs.** The null-variance floor overstates the variance of pooled, multi-market (neg-risk) cells, often 2–10× the empirical clustered SE. Both are shown; the registered bar used both.
- **Up/down sample.** Up/down is a 1/8 hash sample of markets; capacity is scaled ×8.
- **Counterparty typing.** Done for V2 only. Archetypes are static as of the switch. Tiers are monthly; a tier uses observations up to the month start, so very recent behaviour is missed.
- **Related-wallet heuristics are rough.** "Sibling" = first fills < 60 s apart. "Reciprocal" may also catch two independent stub bots hitting each other.
- **V2d window.** May–June 2026 had unusually many longshot wins (the World Cup run-up; insiders_v2 found the same), which depressed maker returns.
- **Censoring.** Design resolution metrics exclude markets that resolved after 07-01.
- **Wallet PnL.** Per-wallet maker PnL excludes transfers and conversions (not on tape).

## 7. Multiple testing

| step | count |
|---|---|
| design scan | 8,528 cells × (pooled + 3 eras) |
| descriptive Q1 tables | about 20 one-way tables |
| registered | 8 rules (Bonferroni K = 8) and 4 Q2 hypotheses (H1/H2 × 2 universes) |
| passed | 5 rules (R1–R5), all at the Bonferroni level; about 0.2 expected by chance under independence |
| R1–R4 | one phenomenon, partly related-wallet flow |
| R5 | marginal at Bonferroni (lower bound +0.17%) and decaying |
| test replay of the whole scan | 171 of 8,160 cells clear the bar (2.1%), concentrated in up/down |

## 8. Production spec

All rules are written against the production `trades` table (`time, block_number, tx_hash, log_index, address, role, direction, usd_amount, token_amount, price, condition_id, nonusdc_side, market_id, event_id`, plus `counterparty` and `fee`) and `polyscanner_marketresolution`.

Common definitions:
- p1 = price if `nonusdc_side` = 'token1', else 1 − price.
- long1 = +1 if (direction = 'BUY') = (nonusdc_side = 'token1'), else −1.
- q = p1 if long1 = +1, else 1 − p1; pos = token_amount·q.
- payoff1 from `winning_index`; [1,1] payouts pay 0.5.

**P1 — Maker economics panel** (nightly, trailing 30 and 90 days; informational)
- Rows: role = 'maker'.
- Per (condition_id, second): ask = Σ p1·tok / Σ tok over long1 = −1 fills; bid = the same over long1 = +1 fills.
- mid(T) = (last ask + last bid)/2, each ≤ 1800 s old (60 s for crypto_updown).
- Per fill:
  - es = long1·(mid(t−1) − p1)·tok;
  - rs_60 / rs_3600 = long1·(mid(t+h) − p1)·tok, using payoff1 once resolved;
  - rr = long1·(payoff1 − p1)·tok − fee.
- Group by category (up/down by window), two-sided band max(q, 1−q) ∈ {.50–.65, .65–.80, .80–.90, .90–.95, ≥.95}, and time to scheduled end.
- Output Σpos, es/Σpos, rs/Σpos, adverse selection = (rs − es)/Σpos, rr/Σpos on resolved fills, event-clustered SE, events, $/day.
- `GET /api/research/maker_economics`.

**P2 — Counterparty toxicity** (wallet profile, nightly)
- For taker w: the makers' rr and rs_3600 per $ against w (rows role = 'maker' and counterparty = w).
- Shown with the existing `informed_score` tier: t ≥ 2 takers cost makers 3.5–4.5% per $; retail archetypes give makers +1.0–1.4%.

**P3 — Related-wallet flag** (data quality)
- Pairs (maker, counterparty) whose first fills are < 60 s apart, or that are reciprocal maker/taker pairs within the same market-hour.
- Flag their fills so volume and PnL stats can exclude them. They are 56% of the young-market cheap-side PnL.

**P4 — Strategy status: nothing deployable from this host** (CLOB API blocked).
- **Paper monitors only:**
  - (a) Young-market stubs: per new non-updown market, maker fills in its first hour with q < 0.10. Track clean (non-flagged) maker PnL per day (test: $10.7k/day market-wide). Alert if the 30-day clean figure turns negative.
  - (b) Up/down 5m favorite band .90–.95: rr per $ by sweep depth. A sweep is the fills of one counterparty in one second, ranked by price (test: −0.57% / +1.44% / +5.79%). Alert if depth ≥ 2 turns negative.

## 9. Reproduction and files

From `/home/aula/apps/polyscanner`, each script runs through `research/makers_v2/run.sh <script> [arg]`, a throwaway `polyscanner-research` container at threads = 2 / 8 GB with spill capped at 4 GB.

| step | runtime |
|---|---|
| `01_markets.py` | 4 min |
| `02_wallets.py` | 4 min |
| `03_tape.py v1` | 19 min |
| `05_engine.py v1` | 80 min |
| then `rm -rf cache/tape_v1` | — |
| `03_tape.py v2` | 8 min |
| `04_fees.py` | 4 min |
| `05_engine.py v2` | 34 min |
| `06_tiers.py` | 1 min |
| `07_q1.py` | 8 min |
| `08_q2.py` | 3 min |
| `09_q3_design.py` | 10 min |
| `MAKERS_TOUCH_TEST=1 run.sh 10_test.py` | once, 54 min |
| `11_young_audit.py` | 1 min; needs tape_v2, so rerun 03 v2 first |

`run.sh all` runs 01–09.

**Scripts:** `makers_common.py`, `report_lib.py`, `01_markets.py` … `11_young_audit.py`, `run.sh`.

**Results:** `research/makers_v2/results/*.csv`, 55 files, 13 MB:
- `markets_summary`, `tape_summary_v1/v2`, `wallets_archetypes`, `fees_*`, `tiers_summary*`;
- `q1_*`, `q2_*`, `q3_segments`, `q3_scan`, `q3_candidates`, `q3_selected`;
- `test_rules`, `test_rules_by_month`, `test_q1_*`, `test_q2_*`, `test_scan`;
- `young_*`.

**Kept cache:** 7.4 GB, gitignored: `out_v1_design` (2.6 GB), `out_v2_design` (2.0 GB), `out_v2_test` (2.4 GB), `markets`, `wallets`, `tiers`, `fees`, and `logs/` (which includes `10_test_frozen.py`; its code is identical to the current `10_test.py` by AST comparison). That is enough to rerun 06–10 without the engines. `out_v1_design` can be dropped if disk is tight; only the design numbers of 07–09 need it.

**Deleted scratch:** `tape_v1` (4.2 GB), `tape_v2` (2.6 GB), `tmp`.
