# insiders_v2 — Can insider-like flow be detected in advance and followed profitably?

_Study `research/insiders_v2`. Data: the V1 tape (`trades_v`, 2022-11-21 → 2026-04-28) and the V2 chain tape with the exact fee each fill paid (`trades_v2`, 2026-04-28 → 2026-10-10). Scripts `01…09_*.py` produce every number; tables are in `results/*.csv`._

## Verdict

**No.**

**The one-shot test failed for every rule.**
- Test: V2 signals from 2026-07-01 to 09-30, in markets resolved by 2026-10-10, rules pre-registered.
- None of the 7 follow rules made money after fees at a +30 s entry.
- None passed the bar: a 95% event-clustered CI lower bound above 0 with at least 30 events. None came near the Bonferroni bar.
- The best point estimate was +5.8% [−12.6, +24.4], on 76 events.
- In the variant scan, 0 of 184 variants had a positive net return in design, and none had a CI lower bound above 0 in design or in validation.

**Informed wallets carry real information, but a follower cannot capture it.**
- Wallets with a strong +1h-markout record that enter thin markets beat the outcome by +2.3 to +3.5c per token at their own fills, in every period.
- By the time a follower buys (window +30 s to +10 min) the price has already moved 2.0–2.5c. That is 70–85% of the edge gone.
- The +0.3 to +1.1c that remains is smaller than the taker fee.

**The famous fresh-wallet longshot wins are real but cannot be picked out in advance.**
- They are large: the biggest was $429k at 9c, which made +$4.3M.
- The traders-study flag fires on 46 of the 50 biggest V2 wins, yet following every flag in the test returned −19% [−53, +20].

## Executive summary

1. **Test (July–September 2026, run once, K = 7 rules): no rule passes.** Net return per $ at +30 s, with 95% event-bootstrap CIs:

   | rule | what it flags | net return [95% CI] | events |
   |---|---|---|---|
   | R1 | fresh-wallet longshot (traders study §4 flag, unchanged) | −19.0% [−52.9, +20.0] | 175 |
   | R2 | wallet with an informed record enters a thin market | −1.3% [−3.1, +0.6] | 2,684 |
   | R3 | wallet's first-ever fill is a buy of ≥ $20k | +5.8% [−12.6, +24.4] | 76 |
   | R4 | order moves a thin market's price by ≥ 3c | −4.6% [−5.8, −3.3] | 5,709 |
   | R5 | one wallet repeatedly buys a cheap token | −12.4% [−26.5, +2.1] | 383 |
   | R6 | wallet with a past longshot win buys a longshot | −8.7% [−15.3, −2.1] | 1,361 |
   | R7 | several wallets build up a cheap token | −11.6% [−17.0, −5.9] | 1,997 |

2. **The answer does not depend on how the follow trade is modelled.** It holds:
   - at +2 min and +10 min entries (both worse);
   - at the all-side maker VWAP (the market price);
   - at the next buy-side fill, however late;
   - at the cheaper May–June fee schedule;
   - with CIs clustered by resolution day.
   No variation pushes a lower bound above 0.

3. **Fees are the binding cost, and they rose during the test.**
   - The measured V2 taker fee is about r·(1 − p) per $ of notional, i.e. r·p(1−p) per token.
   - r ≈ 3% for sports in May–June, rising to about 4.5% by August; about 2–2.5% for politics and other; about 6% for crypto_other.
   - So a 5c longshot pays 3–6% of notional, and a 95c favourite pays 0.1–0.2%.
   - The test bets paid 1.6–3.5% of notional on average.

4. **The information is mostly gone before a follower can buy.** R2's wallets (informed record, entering a thin market), per token:

   | period | edge at the wallet's own fill | price moved before follower entry | follower edge left | fee |
   |---|---|---|---|---|
   | design | +2.34c | +2.00c | +0.34c | 0.64c |
   | validation | +3.53c | +2.46c | +1.07c | 0.61c |
   | test | +2.75c | +2.15c | +0.60c | 0.92c |

   Before fees R2 made +0.4% in the test; after fees −1.3%.

5. **The fresh-longshot pattern from the traders study replicates.**
   - Fresh wallets' longshot bets win *less* often than the price they paid, and less often than non-fresh wallets' longshot bets.
   - Win rate divided by the price paid, at the $1k crossing: fresh 0.79 on the V1 tape and 0.91 in the V2 test, against 1.03 and 1.11 for non-fresh wallets.
   - The test flag won 11.8% of the time against a 12.8c entry.
   - The exception was the validation window (May–June 2026, the World Cup run-up). There every longshot class beat its price (fresh 1.40, non-fresh 1.22) and the flag returned +35% [−10, +86]. It reversed in the test.

6. **No candidate family had a robust edge in design or validation.**
   - Price impact, build-ups, repeat buyers and prior longshot winners lost in every period, by −3.7% to −9.5% per $.
   - First-fill whales (R3) and informed entrants (R2) were within ±1% in design and ±4% in validation.
   - Splitting by category, esports, or hours to the scheduled end found no subset that held across periods. Example: R2 in esports was −0.4% in design, +10.8% [+2.9, +17.8] in validation, and −1.2% [−5.9, +3.5] in the test.

7. **Where there is information, there is little room to trade.** Capacity is the buy-side USD available within 2c of the entry over the 10-minute window. Medians per test bet:
   - R2: $474 ($341 if the signal wallet's own continued buying is excluded).
   - R4 (thin markets): $30.
   - The large capacities belong to rules in liquid sports markets that lost money: R3 $12.2k, R5 $11.9k.

8. **The big fresh-wallet wins are mostly sports bets, many placed on game day.**
   - The 50 largest V2-era longshot wins by fresh or one-bet wallets made $14.3M together. 64% are sports; 20 are "Spain wins the World Cup".
   - The median first buy was 276 h before resolution. The largest were game-day bets: Spain (2026-06-15 game) 4.8 h before, Argentina 14 h, UFC 328 11 h, Spurs–Knicks 1.3 h.
   - Across all fresh-wallet longshot positions (≥ $1k at ≤ 20c, 2,051 positions): 12.3% win against a 10.1c mean price. Weighted by stake they made +$7.6M on $14.9M, because of a handful of huge winners.
   - One-bet wallets lost: 4.4% wins against 8.4c, −$1.3M on $2.6M.

9. **Multiple testing.**
   - 184 variants were scored on 2 periods (368 cells), plus 250 descriptive conditioning cells.
   - The test touched 7 rules, once.
   - At 95%, about 0.35 false passes would be expected by chance; 0 were observed.

10. **Recommendation.**
    - Do not build a copy-trading or follow feature.
    - Keep the traders study's `fresh_longshot` flag as a descriptive "unusual" label.
    - At most, show "informed wallet entered a thin market" as an informational alert, together with the measured decay. It is not a trading signal.

## Data and methods

### Market table (`01_markets.py`)
- 2,679,285 markets: the union of `markets_v` and `markets_v2`.
- **Payoff.** Taken from `markets_v2` first. It agrees with the V1 catalog on all 725,546 markets both resolve, and it resolves 180,595 V1-era markets the catalog snapshot missed. A [1,1] (50-50) resolution pays 0.5.
- **Category.** The production category.
- **Event cluster.** The catalog event, else the neg-risk market, else category × resolution hour (chain-discovered binary markets carry no event id).
- **Scheduled end.** The catalog end date, else the last date the question text names. For V2 chain markets this is known only partly:

  | category | from catalog | from question text |
  |---|---|---|
  | sports | 5.4% | 2.9% |
  | other | 3.7% | 13% |
  | politics | 21% | 14% |
  | culture | 10% | 37% |
  | economics | 17% | 41% |
  | weather | 4% | 95% |
  | crypto_other | 4% | 95% |

### Compact tapes (`02_tape.py`)
- Non-updown markets only. Crypto up/down is left out: its "information" is the Binance price, which research/crypto_updown covers as a latency race.
- **V1:** 459,063,863 fills (266.9M maker fills, $24.05B maker USD) in 595,759 markets.
- **V2:** 313,288,976 fills (188.1M maker fills, $14.40B maker USD, $146.4M taker fees) in 1,253,503 markets.
- **Integrity check:** on all 565,406 V1-only markets, the V1 tape's maker USD equals production `analytics_marketstats` maker volume to the cent ($22.59B).

### Wallet history and informedness (`04_wallets.py`)
- 3,201,716 wallets, of which 550,198 were first seen after the V1→V2 switch.
- Each wallet's first fill anywhere (up/down included) and its first 12 market entries.
- Point-in-time informedness ledger, each observation stamped with the time it became public:
  - 'res': 102.1M taker returns on resolved markets;
  - 'mo': 119.3M taker +1h markouts, one per (market, week);
  - 'lsw': 10,360 won longshots.

### Probes (`05_probes.py`)
A probe is a moment a live monitor could have acted on.
- Two kinds: every taker BUY order of at least $100, and every entry-episode crossing of $1k / $5k.
- Each probe carries only ex-ante features:
  - the market's prior price, prior-24h maker USD and 6h / 24h price drift;
  - the price swept in the probe's block;
  - buyer counts over the trailing 6h / 24h;
  - wallet age and prior markets;
  - informedness as of t.
- 12.6M V1 probes and 7.4M V2 probes (3.05M validation, 3.75M test after the resolution filter), kept under the loosest rule cut.

### Periods
- **Design:** the V1 tape.
- **Validation:** V2, 2026-04-28 → 06-30.
- **Test:** V2, 07-01 → 09-30, in markets resolved by 2026-10-10 16:00 UTC. Touched once.

### Follow trade (identical in every period)
- Signal time t is the signal fill's block time.
- **Entry:** VWAP of the BUY-side maker fills of the signalled token (other takers buying it, which is what a taker follower pays) over [t + 30 s, t + 630 s).
- The signal fill's own price is never the entry.
- If no buy-side fill exists in that window there is no bet; the fill rate is reported.
- **Cost:** the measured taker fee for the entry's category × price decile.
  - Design and validation use the validation months' schedule (V1 had almost no fees, so this is the cost of following today).
  - Test bets use their own month's schedule.
- One $1 bet per (market, token) per rule, at the rule's first flag, held to resolution.
- Net return per $ = payoff / (entry · (1 + fee)) − 1.

### Uncertainty
- Poisson bootstrap over event clusters.
- Robustness check: clusters of category × resolution day.

### No lookahead
- **Market features** use fills strictly before the probe's block.
- **Buyer counts** use fills up to the same second (all of it is on chain by the time the probe is visible, 10–15 s later).
- **Wallet features** use first fills only.
- **Informedness** uses only observations public before t:
  - for resolutions, the chain resolution time, or before ~2026-03 the last fill (if decisive) or the scheduled end, plus 1 h;
  - for markouts, 1 h after the group's last fill.
- **The actual resolution time** is used only to describe signals after the fact, never as a rule input.

### Families and grid (`06_design.build_grid`, 184 variants)

| family | definition | grid | n |
|---|---|---|---|
| F1 fresh longshot | Wallet ≤ 7 days old with ≤ 2 prior markets. Its entry episode (all its buys of one token within 24h of its first) crosses $1k / $5k at a VWAP ≤ qmax. | crossing $1k / $5k × qmax 20c / 10c | 4 |
| F2 price impact | A taker buy that swept ≥ imp above the last price and was ≥ share of the prior-24h maker USD, in a market with ≤ vmax of it, ending in a price range. | imp 3 / 5 / 10 / 20c × share 25% / 100% × vmax $2k / $20k / ∞ × price ≤35c / ≤90c / 35–90c | 72 |
| F3 first fill | The wallet's first-ever fill (V1+V2, any market) is a taker buy ≥ zmin at ≤ qmax. | zmin $1k / $5k / $20k × qmax 35c / 90c | 6 |
| F4 build-up | ≥ nmin distinct wallets (each buying ≥ $50 as takers) bought the token for ≥ umin over h hours, the price drifted up ≥ dmin over the same h, and the price is ≤ 35c. | h 6 / 24 × nmin 3 / 5 / 10 × umin $2k / $10k × dmin 3c / 5c | 24 |
| F4r repeat buyer | The signal wallet itself bought ≥ nmin times for ≥ umin within 6h, drift ≥ 3c, price ≤ 35c. | nmin 3 / 5 × umin $2k / $10k | 4 |
| F5 informed entering | A wallet whose informedness t ≥ tmin as of t (≥ 5 observations, ≥ 20 fills; t = mean·√n / √(var + τ²)) enters a market (its first fill there ≤ 1h old) with a taker buy ≥ zmin, in a market with ≤ vmax prior-24h maker USD. The score is either 'res' (resolution returns) or 'mo' (+1h markouts). | score res / mo × tmin 1 / 2 / 3 × zmin $500 / $2k × vmax $5k / $50k / ∞ × price ≤90c / 35–90c | 72 |
| F5w past longshot winner | A wallet with a won longshot (≥ $1k at ≤ 20c) public before t buys ≥ zmin at ≤ 35c. | zmin $1k / $5k | 2 |

**Variance floor in the informedness score.** τ = 0.1 for 'res' and 0.05 for 'mo', fixed before the scan. Without it, a wallet that only buys 99c favourites (tiny, near-constant returns) would score t in the thousands.

**Selection, stated in 06 before the scan.** Per family, the variant with the highest worse-of-two (design, validation) net return at +30 s, among variants with ≥ 100 bets / 50 events in design and ≥ 30 / 20 in validation. F1 was meant to be fixed to the traders flag; the selection rule picked that variant anyway.

**Pre-registration.** The 7 winners were frozen into the header of `07_test.py` (2026-10-11 18:13 UTC).
- **Pass:** 95% CI lower bound > 0 with ≥ 30 events that have a filled bet.
- **Survives multiple testing:** passes, and also has a (1 − 0.05/7) CI lower bound > 0.
- Everything else (other delays, other entries, other fees, other clusterings, months, capacity, excess over baseline) is reported but cannot rescue a rule.

## 1. The V2 taker fee schedule (`03_fees.py`)

Taker BUY fee per $ of notional, by entry-price decile. "Design" pools Apr 28 – Jun 30; August shown for comparison.

| category | design 0–10c | 10–20c | 30–40c | 50–60c | 90–100c | Aug 0–10c | Aug 50–60c |
|---|---|---|---|---|---|---|---|
| sports | 2.89% | 2.58% | 1.96% | 1.38% | 0.11% | 4.68% | 2.30% |
| politics | 2.26% | 1.90% | 1.34% | 0.86% | 0.03% | 2.73% | 1.51% |
| other | 1.97% | 1.60% | 1.07% | 0.91% | 0.04% | 2.96% | 1.24% |
| culture | 4.68% | 4.16% | 3.14% | 2.16% | 0.07% | 4.78% | 2.27% |
| economics | 4.20% | 3.04% | 2.53% | 1.78% | 0.04% | 4.82% | 2.32% |
| crypto_other | 5.76% | 5.75% | 4.14% | 2.96% | 0.07% | 6.59% | 3.17% |
| weather | 4.63% | 3.87% | 2.95% | 2.20% | 0.07% | 4.66% | 2.24% |

- **Shape.** The fee per $ divided by (1 − p) is close to constant. For sports, pooled over V2, it runs 3.6–4.4% across all prices. So the fee per token is r·p(1−p).
- **Fees rose in the test quarter.** Sports 0–10c: 2.9% → 3.6% / 4.7% / 4.4% in Jul / Aug / Sep.
- **Some taker buys pay no fee:** politics 16–34%, other 11–28%, sports about 0% (2.8–4% from September). See `fee_free_share.csv`.

## 2. Design (V1) and validation (V2, to 2026-06-30)

The selected variant per family. Net return per $ at +30 s.

| rule | period | bets filled | events | win | entry | fee | gross | net [95% CI] |
|---|---|---|---|---|---|---|---|---|
| R1 F1 fresh, $1k, ≤20c | design | 1,747 | 1,159 | 10.6% | 12.5c | 2.8% | −30.4% | −32.1% [−44.7, −19.1] |
| | validation | 308 | 227 | 15.3% | 11.3c | 2.5% | +38.7% | +35.2% [−9.7, +85.5] |
| R2 F5 'mo' t≥2, ≥$2k, 24h maker USD ≤$50k, ≤90c, entering | design | 7,307 | 5,759 | 60.8% | 60.6c | 1.2% | +1.0% | −0.2% [−2.7, +2.2] |
| | validation | 3,046 | 1,518 | 62.4% | 62.1c | 1.1% | +1.8% | +0.6% [−2.3, +3.8] |
| R3 F3 first fill ≥$20k, ≤90c | design | 327 | 275 | 55.1% | 54.8c | 1.3% | +0.9% | −0.4% [−10.7, +11.1] |
| | validation | 90 | 72 | 54.4% | 55.8c | 1.3% | +4.9% | +3.4% [−16.7, +21.7] |
| R4 F2 swept ≥3c, ≥100% of 24h USD, 24h ≤$2k, 35–90c | design | 17,893 (33% filled) | 14,071 | 62.5% | 64.6c | 1.1% | −3.7% | −4.7% [−6.0, −3.5] |
| | validation | 6,622 (45% filled) | 3,357 | 61.2% | 64.2c | 1.1% | −2.7% | −3.7% [−6.4, −0.7] |
| R5 F4r ≥3 own buys, ≥$10k in 6h, ≤35c | design | 1,134 | 1,013 | 30.2% | 30.3c | 2.4% | −4.5% | −6.7% [−16.5, +3.2] |
| | validation | 406 | 296 | 32.0% | 31.2c | 2.1% | +1.6% | −0.5% [−18.0, +17.6] |
| R6 F5w past longshot winner, ≥$5k, ≤35c | design | 3,005 | 2,658 | 26.3% | 26.8c | 2.2% | −5.3% | −7.3% [−13.2, −1.3] |
| | validation | 1,382 | 781 | 26.9% | 26.7c | 2.2% | −2.8% | −4.9% [−14.2, +5.0] |
| R7 F4 ≥5 wallets, ≥$2k in 24h, drift ≥3c, ≤35c | design | 10,671 | 7,700 | 27.8% | 28.9c | 2.5% | −7.3% | −9.5% [−12.5, −6.4] |
| | validation | 3,221 | 1,628 | 25.7% | 27.0c | 2.1% | −6.5% | −8.5% [−15.7, −1.2] |

**Scan totals.**
- Design: 0 of 184 variants had a positive net return.
- Validation: 12 of 184 had a positive point estimate (all four F1 variants, plus F3 and F5 variants near zero).
- No variant in either period had a CI lower bound above 0.

**By year in design** (net at +30 s, `design_by_year.csv`):

| rule | 2024 | 2025 | 2026 (to 04-28) |
|---|---|---|---|
| F1 | −24% | −35% [−53, −17] | −33% [−47, −19] |
| R2 (F5) | +21% [−12, +69] (174 bets) | +0.1% [−3.3, +3.3] | −1.3% [−4.0, +1.6] |
| F2 | −10.0% | −5.2% | −4.1% |

**The traders study's §4 table on this study's follow economics.** Longshot episode crossings at a VWAP ≤ 20c (`design_episodes.csv`, `test_episodes.csv`). "Win / paid" is the win rate divided by the VWAP the bettor paid.

| period | crossing | fresh | episodes | events | win [95% CI] | VWAP paid | win / paid | follow net +30 s |
|---|---|---|---|---|---|---|---|---|
| design (V1) | $1k | yes | 13,574 | 1,611 | 6.1% [4.1, 8.4] | 7.7c | 0.79 | −31% |
| design (V1) | $1k | no | 71,252 | 14,082 | 13.1% [12.1, 14.1] | 12.8c | 1.03 | −21% |
| design (V1) | $5k | yes | 1,627 | 419 | 9.0% [5.8, 13.1] | 10.4c | 0.86 | −40% |
| design (V1) | $5k | no | 9,390 | 3,316 | 14.6% | 13.8c | 1.06 | −16% |
| validation | $1k | yes | 1,410 | 262 | 14.0% [9.0, 17.5] | 10.0c | 1.40 | +1% |
| validation | $1k | no | 25,672 | 2,783 | 15.4% | 12.6c | 1.22 | −8% |
| validation | $5k | yes | 279 | 73 | 17.6% | 10.7c | 1.64 | +19% |
| test | $1k | yes | 547 | 203 | 10.6% [6.3, 14.8] | 11.6c | 0.91 | −33% |
| test | $1k | no | 28,036 | 3,774 | 15.0% [13.7, 16.5] | 13.5c | 1.11 | −17% |
| test | $5k | yes | 106 | 44 | 11.3% | 13.0c | 0.87 | −31% |
| test | $5k | no | 4,183 | 1,149 | 14.6% | 14.1c | 1.04 | −20% |

The validation window was the outlier: every longshot class beat its price there, fresh or not. The test returned to the V1 pattern.

## 3. The pre-registered test (`07_test.py`)

Signals = every flag. Bets = first flag per (market, token). Filled = bets with a buy-side fill in the entry window. Events = event clusters among filled bets.

| rule | signals | bets | filled | events | win vs entry | fee | gross | net +30 s [95% CI] | Bonferroni lower bound | result |
|---|---|---|---|---|---|---|---|---|---|---|
| R1 fresh longshot | 547 | 278 | 238 (86%) | 175 | 11.8% vs 12.8c (0.92) | 3.5% | −16.1% | −19.0% [−52.9, +20.0] | −62.0% | fail |
| R2 informed entering | 10,906 | 8,136 | 7,134 (88%) | 2,684 | 61.6% vs 62.0c (0.99) | 1.7% | +0.4% | −1.3% [−3.1, +0.6] | −3.8% | fail |
| R3 first-fill whale | 120 | 93 | 93 (100%) | 76 | 60.2% vs 53.4c (1.13) | 2.1% | +7.9% | +5.8% [−12.6, +24.4] | −19.9% | fail |
| R4 price impact | 33,596 | 30,015 | 15,045 (50%) | 5,709 | 63.1% vs 64.8c (0.97) | 1.6% | −3.1% | −4.6% [−5.8, −3.3] | −6.3% | fail |
| R5 repeat buyer | 4,128 | 499 | 489 (98%) | 383 | 28.0% vs 29.9c (0.94) | 3.1% | −9.7% | −12.4% [−26.5, +2.1] | −31.8% | fail |
| R6 past longshot winner | 5,717 | 2,587 | 2,474 (96%) | 1,361 | 25.7% vs 26.3c (0.98) | 3.3% | −5.8% | −8.7% [−15.3, −2.1] | −17.5% | fail |
| R7 build-up | 51,872 | 4,002 | 3,601 (90%) | 1,997 | 28.0% vs 29.2c (0.96) | 3.2% | −8.8% | −11.6% [−17.0, −5.9] | −18.7% | fail |

**Sensitivities.** Reported only; none can rescue a rule.

| rule | +2 min | +10 min | all-side VWAP | next fill (≤1h) | design fees | day-cluster CI (+30 s) | excess vs baseline |
|---|---|---|---|---|---|---|---|
| R1 | −15.6% [−49.7, +23.5] | −30.2% [−59.0, +4.9] | −9.0% | −18.9% | −18.1% | [−54.2, +20.1] | +20.7 pp |
| R2 | −1.3% [−3.3, +0.8] | −2.3% [−4.5, +0.0] | −0.6% | −1.0% | −0.7% | [−3.4, +0.8] | +2.2 pp |
| R3 | +5.3% [−13.4, +24.5] | +0.9% [−17.2, +19.1] | +5.9% | +5.8% | +6.5% | [−14.0, +24.7] | +13.8 pp |
| R4 | −5.1% [−6.4, −3.7] | −6.7% [−8.2, −5.2] | −3.3% | −4.9% | −4.1% | [−5.9, −3.2] | −1.2 pp |
| R5 | −12.5% [−26.6, +2.3] | −21.6% [−35.7, −6.9] | −9.7% | −11.5% | −11.5% | [−27.3, +2.6] | +8.3 pp |
| R6 | −9.9% [−16.7, −2.9] | −13.2% [−20.8, −5.5] | −8.5% | −9.7% | −7.7% | [−16.0, −1.3] | +14.3 pp |
| R7 | −11.9% [−17.4, −5.9] | −17.4% [−22.6, −11.5] | −9.3% | −9.6% | −10.8% | [−17.4, −5.7] | +9.4 pp |

**What "excess" means.**
- Excess compares a rule's bets with every test-period taker buy of at least $500 in the same category and entry-price decile.
- A positive excess means the rule picks better than a random big buyer at that price. That is relative information, not profit: those baselines are themselves strongly negative after fees.

**By month** (net at +30 s, `test_by_month.csv`):

| rule | July | August | September |
|---|---|---|---|
| R1 | −11% [−57, +51] | +8% [−66, +90] | −67% [−100, −19] |
| R2 | −0.5% [−3.8, +2.9] | −2.5% [−5.7, +0.4] | −0.5% [−4.1, +3.1] |
| R3 | −10% | +28% | +16% |

R3 has only 22–48 bets per month, so its monthly figures are very noisy.

## 4. Where the information goes

Per token, averaged over filled bets (`design_decomposition.csv`, `test_decomposition.csv`):
- **Own edge** = payoff − the signal fill's own price.
- **Slippage** = entry − own price.
- **Follower edge** = payoff − entry, before fees.

| rule | period | own price | entry | win | own edge | slippage | follower edge | fee per token |
|---|---|---|---|---|---|---|---|---|
| R2 | design | 58.6c | 60.6c | 60.8% | +2.34c | +2.00c | +0.34c | 0.64c |
| R2 | validation | 59.7c | 62.1c | 62.4% | +3.53c | +2.46c | +1.07c | 0.61c |
| R2 | test | 59.9c | 62.0c | 61.6% | +2.75c | +2.15c | +0.60c | 0.92c |
| R3 | design / validation / test | 55c / 55c / 53c | | | +0.1 / −0.9 / +7.2c | −0.4 / +0.4 / +0.3c | +0.6 / −1.4 / +6.9c | 0.6–1.0c |
| R4 | design / validation / test | 63c / 62c / 63c | | | −0.5 / +0.5 / +1.4c | +1.5 / +2.3 / +2.3c | −2.0 / −1.8 / −0.8c | 0.6–0.9c |
| R1 | design / validation / test | 11c / 11c / 12c | | | −0.5 / +4.5 / +0.5c | +1.4 / +0.3 / +1.1c | −1.9 / +4.2 / −0.6c | 0.3–0.4c |
| R5 / R6 / R7 | test | | | | −0.7 / −0.6 / +0.3c | | −1.4 / −0.6 / −0.9c | 0.8c |

**What the table shows.**
- **R2 is the only rule with genuine, stable information.** Its own edge is positive in all three periods.
- **That information is absorbed within the follower's window,** which matches the ~5-minute information half-life measured in research/signals.
- **The fee is larger than what is left.**
- **R3's test edge is not stable.** It survives the delay in the test (+6.9c), but it was zero in design and validation, and there are only about 30 bets a month.
- **Price-impact sweeps (R4) carry no information.** The sweeper's own edge is about 0, and the follower pays the move.

## 5. Capacity (test)

Buy-side maker USD within 2c of the entry over [t + 30 s, t + 630 s), per bet:

| rule | median | median, excluding the signal wallet | sum over the quarter |
|---|---|---|---|
| R1 | $6,064 | $4,204 | $11.5M |
| R2 | $474 | $341 | $25.9M |
| R3 | $12,201 | $5,154 | $7.3M |
| R4 | $30 | $14 | $5.4M |
| R5 | $11,938 | $6,892 | $19.4M |
| R6 | $6,382 | $3,847 | $64.7M |
| R7 | $1,781 | $1,363 | $30.1M |

- The quarterly sums overlap and are what others actually bought, not what a follower would get.
- At a realistic 10–20% participation, R2 would deploy a few $M a quarter. That is moot at −1.3%.

## 6. Conditioning by category and time to end (descriptive)

Source: `design_conditioning.csv` for the design and validation winners, `test_breakdown.csv` for test bets (from `09_test_breakdown.py`, splits only, no selection).

**Nothing holds across periods.**

**R2 by category:**

| category | design | validation | test |
|---|---|---|---|
| sports | −1.0% [−3.4, +1.2] | −2.1% | −1.3% [−3.4, +0.7] |
| politics | +15.8% [−8.7, +61] | +11.1% [−7.5, +30] | −0.6% [−12, +10] |
| esports | −0.4% | +10.8% [+2.9, +17.8] | −1.2% [−5.9, +3.5] |

**R1 by category (test):** sports +0.7% [−42, +50], other −27%.

**Hours to the scheduled end:** no bucket is consistent.
- That end time is unknown for most V2 sports and other markets, so this conditioning is thin there.
- Within 24h of the end, R1 is +65% [−95, +301] on 20 bets in the test.

## 7. Case studies (`08_cases.py`; addresses only, no identification)

**Population: V2-era longshot positions.** Buys of one token totalling at least $1k at a VWAP of at most 20c, in resolved non-updown markets, May–October.

| wallets | positions | distinct wallets | win | mean VWAP | win / VWAP | stake | PnL (net of fees) | PnL / stake |
|---|---|---|---|---|---|---|---|---|
| fresh at entry | 2,051 | 1,654 | 12.3% | 10.1c | 1.21 | $14.9M | +$7.6M | +51% |
| one-bet (lifetime = 1 market) | 478 | 478 | 4.4% | 8.4c | 0.52 | $2.6M | −$1.3M | −51% |
| all other wallets | 78,767 | 12,050 | 9.2% | 12.5c | 0.74 | $341.4M | +$15.5M | +4.5% |

Fresh-wallet winners made +$14.7M and losers lost −$7.1M. The aggregate profit is a few huge winning stakes. A $1-per-flag follower is equally weighted, enters later and pays the fee.

**The largest wins by fresh or one-bet wallets** (`cases_top.csv`, top 50; first 10 here). The last column is whether the R1 flag fired on the position.

| first buy (UTC) | address | market | stake | VWAP | PnL | wallet at entry | first buy → resolution | R1 flag |
|---|---|---|---|---|---|---|---|---|
| 2026-06-15 | 0xed64a7bf029040aa331abc87902434d815ef217d | Will Spain win on 2026-06-15? | $429,062 | 9.1c | +$4,303,208 | 14 min old, 1 prior market | 4.8 h | yes |
| 2026-06-28 | 0x476e1322d1a412fa0325527b8c3bc5e707b1396d | Will Spain win the 2026 FIFA World Cup? | $446,715 | 13.3c | +$2,891,197 | new | 512 h | yes |
| 2026-07-03 | 0x9468bb7e53c8a5f13cc283f2aed950ebf9865d4b | Will Argentina win on 2026-07-03? | $243,086 | 15.0c | +$1,216,988 | new | 14 h | yes |
| 2026-05-09 | 0xa380c504a480f591c7dfbf9944fac3994b9b21ff | UFC 328: Strickland vs. Chimaev | $240,109 | 19.0c | +$1,021,105 | new | 11 h | yes |
| 2026-07-09 | 0x7a0219bca476b3640c09fb2e6068176bf80d3b38 | Spain wins the World Cup | $146,676 | 18.8c | +$629,965 | 0.9 days old | 255 h | yes |
| 2026-05-08 | 0xbc7ab79192c6aa7c961eb89260b38ec049a96940 | UFC 328 (one-bet wallet) | $136,957 | 18.4c | +$602,986 | new | 44 h | yes |
| 2026-06-12 | 0xf088d3e04b955be470a221a3e7830d2282f9e6c4 | Spain wins the World Cup | $51,253 | 15.0c | +$289,395 | new | 891 h | yes |
| 2026-05-04 | 0x1b626635d9155f6366298c0f8dc2eac2e546db9c | UFC 328 | $64,150 | 18.1c | +$289,273 | new | 132 h | yes |
| 2026-05-15 | 0x6979b1a23c14e5cf0c6d29310080841d19d4c2a3 | Will Bulgaria win Eurovision 2026? | $19,543 | 6.6c | +$275,060 | new | 43 h | yes |
| 2026-05-16 | 0x349606c1b77f3ba668879cbc9347f15a44cf8fc4 | Will Bulgaria win Eurovision 2026? | $23,869 | 8.3c | +$263,798 | 1.8 days old | 16 h | yes |

**Other notable positions in the top 50:**
- 0x73e237f9…13c3: "Russia × Ukraine ceasefire by May 31", $10k at 7.4c → +$126k, 211 h before resolution.
- 0x1f9372b7…a7441: "Iran closes its airspace by May 24", $18k at 15c → +$42k.
- 0x03772299…12d7 (one-bet wallet): "MicroStrategy sells any Bitcoin by June 30", $2.9k at 2.3c → +$28k.

**Patterns across the top 50:**
- 64% are sports; 20 positions are Spain to win the World Cup; 6 are one-bet wallets.
- First buy to resolution: median 276 h, interquartile range 15–810 h.
- 46 of the 50 were flagged by R1. Following those 46 at +30 s would have returned ×8 on average, but these are winners chosen after the fact. Across all R1 flags in the test the follower lost 19%.

## Multiple testing

| count | what |
|---|---|
| 184 | variants in the grid (`variants_scanned.csv`), each scored on design and validation: 368 cells |
| 250 | descriptive conditioning cells on the 7 winners (category, esports, hours to end); none used for selection |
| 7 | rules tested, once, with a pre-stated bar and a Bonferroni level of 0.05/7 |
| 0 | rules that passed at 95% (≈0.35 expected by chance) |
| 0 | design variants with a positive return, of 184 |

## Caveats and limitations

- **Execution is modelled from fills, not the order book.** The entry is what other takers paid in the window. A follower's own order would move the price further. Capacity counts other wallets' fills; on V1 it also counts the signal wallet's continued buying (V2 can exclude it, which roughly halves capacity).
- **Bets with no fill in the window are dropped.** Fill rates run from 50% (R4, thin markets) to 100%. Using the next fill however late gives the same answer.
- **The fee model is an average.** It is category × price decile. About 25% of politics and other taker buys pay no fee, so a follower there would pay less. But R2 is 82% sports, where almost no fills are fee-free, and gross returns are reported alongside net.
- **The V1 tape has no fees; V2 fees are applied to it.** That is today's cost of following, and is pessimistic relative to V1's own history. The design fees on the test change nothing.
- **The test only includes markets resolved by 2026-10-10.** Long-dated signals drop out. Before about 2026-03, V1 outcome-known times are proxies.
- **Event clusters for some V2 markets are approximate.** Chain-discovered binary markets have no event id, so they are clustered by category × resolution hour. Day clusters give essentially the same CIs.
- **A "fresh" wallet may be an experienced trader on a new proxy wallet.** Funding links are not on the tape, and no de-anonymization was attempted.
- **The validation months were unusual.** All longshots beat their prices in May–June 2026. R1's +35% there was a period effect that reversed in the test.
- **R3 (first-fill whales) is too rare to settle.** About 31 bets a month. Point estimates were −0.4%, +3.4% and +5.8% across the three periods, and every CI straddles 0. A few-% edge can be neither confirmed nor ruled out without about a year more of V2 data.
- **The 'mo' informedness basis is approximate.** It uses (market, week) groups and the τ variance floor. The traders spec uses per-market means.

## What would be needed to trade it

**No rule qualifies.** Every test rule's 95% CI includes zero or lies below it.

**For the one real source of information (R2-type informed entrants), the requirements would be:**
1. **Seconds of latency.** The edge per token is +2.3 to +3.5c, most of it absorbed within the first minutes; sports and up/down absorb it in seconds (research/signals). That means ordering from the mempool or sequencer, not tailing finalized blocks about 10 s behind.
2. **Avoiding the taker fee** (0.6–0.9c per token), i.e. maker-side entry. This is untested: it changes the fill probability and brings adverse selection.
3. **Accepting small size:** about $300–500 within 2c per signal.

Even with all three, the best case is the +0.3 to +1.1c follower edge per token measured here. This study measures no edge that would justify building it. Order-book data, and access to the CLOB API (blocked on this network), would be needed even to test maker-side execution.

## Production spec

- **No signal or follow/alert-to-trade feature is justified.**
- **Keep** `WalletStats.details.fresh_longshot` (traders spec C) as a descriptive "unusual" label, never "informed". V2 track record:
  - test flag win/price 0.92, follow return −19%;
  - fresh wallets' longshot episodes win/price 0.91 vs 1.11 for other wallets.
- **Optional informational alert, "informed wallet entered a thin market".** Not a trading signal. The R2 definition on production tables:
  - **Trigger:** a `trades` row with role = 'taker', direction = 'BUY', usd_amount ≥ 2000 and price ≤ 0.90.
  - **The wallet** has a +1h-markout informedness t-score ≥ 2 as of that time (≥ 5 observations and ≥ 20 taker fills; observations are (market, week) mean markouts, known 1 h after the group's last fill; t = mean·√n / √(var + 0.05²)). Production's `WalletInformed` / informed_score is the natural source; re-derive the cut there.
  - **It is entering:** the wallet's first fill in this market is at most 1 h old.
  - **The market is thin:** maker usd_amount over the previous 24 h ≤ $50k.
  - **Show:**
    - the measured decay: the wallet's own fills average +2.3 to +3.5c per token, a +30 s follower about +0.3 to +1.1c before a 0.6–0.9c fee;
    - a "not a trading signal" disclaimer.
- **Fee model.** This study's measured schedule matches the shape `FeeRate` (`analytics/fees.py`) measures: fee per $ ≈ r·(1 − p). Keep the weekly refresh: fees rose about 50% in Q3 2026.

## Files and reproduction

**Scripts** (`research/insiders_v2/`):

| file | what it does |
|---|---|
| `insiders_common.py` | paths, periods, tape encoding, fee lookup, follow economics and stats, rule definitions, capacity |
| `01_markets.py` | market table: payoff, category, clusters, scheduled end |
| `02_tape.py v1\|v2` | the one heavy pass per era: compact non-updown tape plus wallet entries |
| `03_fees.py` | measured V2 taker fee schedule |
| `04_wallets.py v1\|v2` | wallet tables, informedness ledger, V1 residue tape |
| `05_probes.py v1\|v2` | candidate signal fills with ex-ante features and follow entries |
| `06_design.py [cap_v1]` | variant scan on design and validation, winners, capacity cache |
| `07_test.py` | the one pre-registered test run |
| `08_cases.py` | case studies |
| `09_test_breakdown.py` | descriptive splits of the test bets |
| `run.sh` | runs steps in throwaway containers |

**Results** (`results/*.csv`, 8 MB):
- Data and fees: markets_summary, tape_summary_v1, tape_summary_v2, fee_schedule, fee_by_cent, fee_free_share, ledger_summary_v1, ledger_summary_v2, probes_summary_v1, probes_summary_v2.
- Design and validation: variants_scanned, design_grid, design_ranking, design_winners, design_decomposition, design_conditioning, design_by_year, design_baseline, design_episodes.
- Test: test_results, test_by_month, test_episodes, test_bets (per-bet detail, no addresses), test_breakdown, test_decomposition.
- Case studies: cases_population, cases_top.

**Rerun everything:** `research/insiders_v2/run.sh all`, about 4.5 h on the contended host. Each step runs in a throwaway `polyscanner-research` container at threads=2 / 8GB, one at a time, with DuckDB spill capped at 4 GB.

Step times in this run, in order:

| step | time |
|---|---|
| 01 markets | 9 min |
| 02 v1 | 33 min |
| 04 v1 | 24 min |
| 05 v1 | 58 min |
| 06 cap_v1 | 5 min |
| prune tape_v1 | — |
| 02 v2 | 17 min |
| 03 fees | 3 min |
| 04 v2 | 24 min |
| 05 v2 | 24 min |
| 06 | 12 min |
| 07 | 5 min |
| 08 | 4 min |
| 09 | < 1 min |

**Disk.**
- The cache peaked at about 14 GB.
- **Kept** (3.7 GB, gitignored): markets, probes_v1, probes_v2, wallets, wallet_firsts, firsts_* / wagg_*, fees, cap_v1, addresses_v1 (all .parquet), plus logs. That is enough to rerun 06 (V2 capacity then left empty) and 09. 07 and 08 need `02_tape.py v2` again (17 min).
- **Deleted scratch:** tape_v1 (5.5 GB), tape_v2 (4.9 GB), tape_v1r, ledger (3.5 GB), obs_*, entries_*, and the per-bucket probe parts.

**Reproducibility note.** 05 v1 ran against the first version of the V1 ledger, which held all V1 observations. The current `04_wallets.py v1` leaves out one subset: the resolved-market returns and won longshots of markets still trading within 2 days of the switch. Those are computed once in `04_wallets.py v2`, using both eras' fills. So a fresh `run.sh all` differs only for V1 probes in the last ~2 days before the switch.
