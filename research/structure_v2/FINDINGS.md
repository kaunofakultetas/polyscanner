# Structural mispricings: neg-risk sets, nested ladders, early life

Study `research/structure_v2/`.

**Data**
- V1: the clean tape `trades_v` (maker fills, 2022-11-21 → 2026-04-28).
- V2: the chain tape `trades_v2` (2026-04-28 → 2026-10-10), with each fill's fee.
- Markets: `markets_v` ∪ `markets_v2`; V2 resolutions come from chain, up to 2026-10-10.
- Crypto up/down is excluded throughout.

**Windows**
- Design: V1 plus V2 2026-04-28 → 06-30.
- Test: V2 decisions 2026-07-01 → 09-30, resolved by 2026-10-10. Nine rules were frozen in `13_test.py` (header + `REGISTERED`, 2026-10-11 16:50 UTC) before any test data was read, and the test window was then evaluated once.

**Conventions**
- All CIs are 95%, clustered by event: for Q1 the neg-risk set, for Q2 the ladder family, for Q3 the event (else the set, else category × resolution day).
- Returns are net per $1 staked, after the measured V2 taker fee on every leg. V1 is charged the same fee, although it was mostly fee-free, so V1 numbers are conservative.
- "c" means cents per $1 of payoff.
- "$-weighted" means each trade is weighted by the dollars that could actually be staked at its fills.

## Verdict

**Mostly no.**
- **Neg-risk sets (Q1).** Basket arbitrage in neg-risk sets is frequent, but set-trading wallets close it within seconds. A taker who sees it 15 s late and acts 30 s later loses out of sample: Yes basket −1.1% per $ [−4.6, 2.5], No basket −5.3% [−8.1, −2.5].
- **Early life (Q3).** Young markets overprice Yes in V1 (+3.0 pp one hour after the first fill) but barely in V2 (+0.6 pp). No early-life rule clears costs except a fragile weather-longshot sliver: +0.6% per $ [0.0, 1.2], about $7 a day.
- **Ladders (Q2).** The one structural edge that survives fees and the delay out of sample is monotonicity violations in nested ladders.
  - The registered rule passed: +11.7% per $ [7.7, 15.8] on 371 families.
  - But 59% of its test profit came from pairs that the study's own question parser had nested the wrong way round. Those were directional bets, not arbitrages.
  - On the audited pairs it returns +9.6% [5.8, 13.4] per $, $-weighted +3.2%. That is about $9 a day of profit on about $290 a day of stake, for the whole market.
  - It is real, but not worth capital.

## Executive summary

1. **Fees set the bar.**
   - The V2 taker fee per token is k·p(1−p). By category, k is:

     | other | politics | sports | economics | culture | weather | crypto_other | pooled |
     |---|---|---|---|---|---|---|---|
     | 0.020 | 0.021 | 0.030 | 0.040 | 0.048 | 0.050 | 0.064 | 0.037 |

   - As a share of notional this is 3.5% at 5c or below, 1.8% at 50c and 0.3% at 90c.
   - Makers pay almost nothing (0.0014%).
   - A basket of ten 10c legs costs about 3.3c in fees per $1 of payoff.
2. **Q1: deviations are frequent, small and short-lived.**
   - Share of V2 design set-time where the basket can be priced: the Yes-basket sum is below 1 by at least 0.5c 10% of the time (19% in V1), and above 1 by at least 0.5c 80% of the time. The full No basket is over-round by at least 0.5c 38% of the time (at least 2c, 19%).
   - Episodes (any positive deviation at fills at most 60 s old) per day: 571 Yes and 2,700 No.
   - Median duration is 18 s for Yes and 58 s for No; median size 1.0c and 1.6c (90th percentile 8.1c and 4.6c).
   - 46% (Yes) and 71% (No) of episodes end only because the fills age out, not because someone traded them away.
3. **Q1: trading the baskets 45 s late fails.**
   - Design: Yes basket V1 +5.9% [−5.1, 16.8], V2 +3.4% [−3.7, 10.5]. No basket V1 −4.0% [−5.3, −2.8], V2 +0.7% [−5.6, 6.9].
   - Test: Yes −1.1% [−4.6, 2.5] ($-weighted −5.9%). Yes "sweep" subset +5.3% [−0.8, 11.3] ($-weighted −2.4%). No −5.3% [−8.1, −2.5].
   - Baskets that complete earn about −0.3%: by our fills the gap is gone or eaten by fees.
   - 59–69% of baskets cannot be completed within 60 s. The partial baskets are adversely selected (No partials −7.7% [−11.8, −3.5]).
   - A faster taker (5 s / 10 s) does not fix it: Yes +0.2% [−2.9, 3.2], No −3.4% [−6.0, −0.8].
4. **Q1: who captures it.** A "set event" means a wallet entered at least 3 legs of one set within an hour.
   - V2 design: 290,331 set events by 53,365 wallets, $466M traded, +$1.63M net after −$1.43M of fees.
   - 1,245 arbitrage-like wallets (at least 5 set events, and set events at least 30% of their volume) netted +$1.20M on $201M after $0.55M of fees. The top 10 wallets hold 36% of set volume.
   - In fee-free V1, No-basket set events earned +0.54% [0.21, 0.88]. In V2 they lost money net of fees: −$0.42M (gross +$53k, fees −$492k).
   - No baskets are assembled in a median 3 s.
   - In the test, the first closing taker at an opportunity's start is a design-window set-event wallet 58% (Yes) / 71% (No) of the time. The next closing taker arrives a median 5–6 s after the start.
5. **Q2: violations at real fills.**
   - 171,951 ladder families (702,688 markets) were parsed from question text: dates, reach/dip paths, above/below strikes, over/under lines, N+ props and spreads.
   - Nesting was validated: the impossible-outcome rate is at most 0.21%.
   - V2 design has about 180 violation episodes a day: O/U 61, spreads 24, dates 24, paths 27, strikes 20.
   - Median size is 1–5c (90th percentile 8–35c), and 61–93% end by fill expiry. These are stale prints in thin ladders, not live quotes.
6. **Q2: the registered pass, and its audit.** The pair trade buys No on the stricter market and Yes on the looser one, at the next real fills 45 s after the signal, paying both fees.
   - Test result: +11.7% [7.7, 15.8] per $ on 371 families, $-weighted +6.3% [0.4, 12.1]: **PASS**.
   - Path ladders alone: +15.9% [7.1, 24.6] on 52 families: **PASS**.
   - Auditing the most profitable families found two parser defects:
     - "by July 31?" was read as 2027 because the market resolved 12 days late.
     - "$250" was read as $250 against "$225B" (a unit typo).
   - 147 test trades in 5 families were therefore bets, not arbitrages. They made 59% of the test profit. One such family also made 76% of the V1 design ladder profit.
   - Audited test result: +9.6% [5.8, 13.4], $-weighted +3.2%, $9/day of profit on $290/day staked. Paths are unchanged at +16.1% [6.9, 25.2], $3.6/day.
   - The audited result is robust to doubled fees, worst fill prices, 15–90 s latency and clustering by event.
7. **Q3: calibration.** Young Yes/No markets overpriced Yes in V1, measured on point-in-time ("pit") mids, i.e. two-sided mids at the decision time:

   | time after first fill | V1 Yes bias |
   |---|---|
   | 10 min | +3.7 pp [3.2, 4.2] |
   | 1 h | +3.0 pp [2.7, 3.4] |
   | 24 h | +1.4 pp [0.9, 1.8] |
   | 7 d | −0.1 pp [−0.9, 0.7] |

   - "… by <date>?" questions run +5.6 pp [4.1, 7.0] at 1 h.
   - V2 is much smaller: +0.6 pp [0.1, 1.0] at 1 h; by-date questions +5.9 pp [0.9, 11.0] (182 events).
   - Slopes on pit mids are 0.96–1.16, so there is no other early-life miscalibration.
8. **Q3: rules.**
   - Fading the first-hour move loses 10–16% per $. Following it loses 0.2–2.8%. Buying Yes longshots loses 8–45%.
   - The four cells that passed the design bar all buy No on 2–5c Yes/No longshots. In the test:
     - Pooled: +0.47% [−0.11, 1.06], FAIL.
     - Neg-risk +0.60% [0.01, 1.19] and weather +0.64% [0.04, 1.24]: both PASS by a hair. They are almost the same ~2,750 weather trades, with t ≈ 2.0–2.1. This is not significant after correcting for 9 rules, disappears at doubled fees and on pit-only decisions, and is worth $7–9 a day.
     - Binary at 24 h: only 25 events, FAIL.
9. **Multiple testing.**
   - About 1,000 design cells were scanned: Q1 246, Q2 304, Q3 456.
   - 9 rules were registered and 4 passed. These are really 2 findings:
     - Ladders: t = 5.7, or 4.9 after the audit. This survives a Bonferroni correction for 9 rules.
     - Weather longshots: t ≈ 2.1. This does not survive it.
10. **Bottom line.**
    - Structural mispricings exist and can be measured at real fills. Where they are large they are thin (ladders: tens of dollars a day market-wide). Where they are deep they are already arbitraged within seconds (neg-risk sets).
    - Put monitors into production, not strategies: set sums, ladder violations with the corrected parser, and a young-market Yes-bias flag.

## 1. Data and sample

**Markets and tapes**
- Markets: 2,679,285 rows (V1 catalog ∪ V2 chain-only markets, one per condition).
- Tapes (maker fills of non-up/down markets):
  - V1: 266.9M fills, 595,106 markets, $24.05B.
  - V2: 188.1M fills, 1,253,503 markets, $14.40B.
  - Compacted to one row per (market, second, side): V1 156.2M rows, V2 96.6M.

**Groups and panels**
- Neg-risk sets: 81,809 sets with 553,616 traded legs. The set key is `neg_risk_market_id`, else the event's, else the event id.
- Ladder families: 171,951 families with 702,688 legs (binary, non-neg-risk markets).
- Early-life panel: (market, anchor) rows: V1 3,570,636; V2 7,402,440 (1,233,740 markets).

**Fees** (`03_fees.py`, V2 design window)
- 143.8M taker fills, $7.76B traded, $72.4M of fees (0.93%).
- By exchange: exchange 3 BUY 1.16%, exchange 4 BUY 0.85%, SELLs about 0.5%.
- Makers paid 0.0014%.

| category | k | fee as % of notional at <5c / 50c / 90c |
|---|---|---|
| pooled | 0.037 | 3.54 / 1.78 / 0.29 |
| sports | 0.030 | 2.99 / 1.45 / 0.24 |
| politics | 0.021 | 2.36 / 0.98 / 0.13 |
| other | 0.020 | 1.99 / 0.97 / 0.12 |
| economics | 0.040 | 4.65 / 1.89 / 0.26 |
| culture | 0.048 | 4.81 / 2.31 / 0.36 |
| weather | 0.050 | 4.83 / 2.37 / 0.36 |
| crypto_other | 0.064 | 5.40 / 3.08 / 0.52 |

**V2 censoring**
- Markets that resolve after 10-10 are missing from V2.
- For Q3, a market is kept if its scheduled end (the catalog end date, else parsed from the question) is on or before 2026-10-01, or if it is a sports market without a date. This keeps 78.8% of design rows and 75.0% of test rows.

## 2. Methods

**Prices (maker fills only)**
- An ask fill is one where the maker was short token1, i.e. the taker bought the token1-equivalent at price p1. A bid fill is the reverse.
- A price is "fresh" if it is the last fill on that side and at most F = 60 s old. F = 10 s is run as a sensitivity.

**Q1: neg-risk sets**
- Current legs are legs that have been created and not yet resolved. Creation time comes from the catalog; for chain-only markets the creation block is mapped to a time.
- A leg is "dead" if its last price is below 5c and it has had no fill for 1 h; it then enters at its last fill. Without this rule, any set with a dead longshot looks under-round.
- Yes basket: needs a fresh ask on every current leg. Deviation dev = 1 − Σ ask.
- No basket: uses every leg with a fresh bid (k ≥ 2). The NegRisk adapter converts k No tokens into k − 1 USDC at once, so dev = Σ bid − 1.

**Q2: ladders**
- `04_families.py` parses each question into a family and a rank, with strict ⊂ loose.
- dev = bid(strict) − ask(loose).
- The trade buys No on strict and Yes on loose. It pays at least 1, and 2 if the outcome lands between the two lines.

**Episodes**
- An episode is a maximal run with dev > θ, for θ = 0 (1e-9), 1c, 2c and 5c.
- It ends at the fill that removes the deviation, or when a needed fill ages past F ("by expiry").
- "Sweep": all needed legs' fills fall within 2 s at the start.

**Execution**
- Base latency: the opportunity is seen 15 s late and acted on 30 s later. Fast is (5 s, 10 s); slow is (30 s, 60 s).
- Each leg fills at its next real fill on the needed side within 60 s: the VWAP of that fill, with the worst price as a stress test.
- Capacity is the smallest leg's fill size.
- Incomplete baskets are held to resolution. Complete No baskets are converted.
- Rule: act only if the net signal (dev minus the fees at the signal prices) is above 0.
- Return per $ = payoff / (cost + fees) − 1. The engines are fee-free; the report scripts charge fees.

**Q3: early life**
- Anchors: 10 min, 1 h, 6 h, 24 h, 3 d and 7 d after the first fill.
- Decision price: the pit mid (last ask and last bid both within min(age, 1 h)), else the window VWAP.
- Trade at the next fill at least 30 s after the anchor (within 1 h), pay the fee on entry, hold to resolution.
- Calibration: logistic recalibration logit P(win) = a + b·logit(p). Yes bias = mean(p − outcome) on Yes/No markets.
- Rule grid:
  - fade or follow the move since the open (5c / 10c / 20c);
  - buy No or Yes on longshots (2–5c, 5–10c, 10–20c, 20–35c);
  - buy No on all Yes/No markets (5–95c, 35–65c);
  - buy No on "by <date>" markets (5–50c).
  - Anchors 1 h / 6 h / 24 h. Groups: all, each category, neg-risk vs binary.
- Design selection: n ≥ 200, events ≥ 100, t ≥ 3 on V1 2025+ ∪ V2 design, and positive in both halves.

**Who trades it**
- Set event = a (wallet, set) pair where the wallet first entered at least 3 legs within 1 h. Its direction comes from the net token1 position per leg.
- PnL = cash + fee_cash + win1·tok1. It is net of fees in V2; V1 was fee-free.
- Arbitrage-like wallet = at least 5 set events, and set events at least 30% of the wallet's volume.
- Closer = the first taker fill in the closing direction on any leg within 10 min, counted either at the start (the opening fill counts) or strictly after it. Ties go to the smallest address hash.

## 3. Q1: neg-risk sets

### 3.1 How often, how big, how long

Share of set-time where each basket can be priced, and how its sum sits relative to 1:

| | V1 | V2 design | V2, F = 10 s |
|---|---|---|---|
| Yes basket can be priced | 0.3–13% (sports 13%) | 0.3–30% (sports 30%) | 0.3–17% |
| No basket can be priced | 39–59% | 27–52% | 12–24% |
| Yes: under-round ≥ 0.5c / ≥ 2c | 19.2% / 9.9% | 10.3% / 6.9% | 13.9% / 9.7% |
| Yes: Σ ask ≥ 1.005 | 60.0% | 80.4% | 77.0% |
| Full No: Σ bid − 1 ≥ 0.5c / ≥ 2c | 23.2% / 9.3% | 37.5% / 18.9% | 42.8% / 19.7% |
| Σ of last fills within ±0.5c of 1 | 42% | 23% | 24% |

Episodes at θ = 0:

| era | basket | episodes | sets | per day | median duration | ended by expiry | sweep | max deviation, median / p90 |
|---|---|---|---|---|---|---|---|---|
| V1 | No | 591,217 | 19,563 | 697 | 58 s | 62% | 67% | 0.4c / 3.9c |
| V1 | Yes | 95,820 | 10,650 | 113 | 36 s | 59% | 48% | 1.0c / 9.0c |
| V2 | No | 171,446 | 9,280 | 2,700 | 58 s | 71% | 60% | 1.6c / 4.6c |
| V2 | Yes | 36,282 | 4,357 | 571 | 18 s | 46% | 39% | 1.0c / 8.1c |

With F = 10 s, V2 has 2,849 No and 415 Yes episodes a day, with medians of 10 s and 8 s.

### 3.2 Trading the baskets (design; base latency, θ = 0, net signal > 0)

| era | basket | trades / sets | return per $ [CI] | $-weighted [CI] | complete share | stake/day | profit/day |
|---|---|---|---|---|---|---|---|
| V1 | No | 61,486 / 13,070 | −4.0% [−5.3, −2.8] | +0.4% [−0.9, 1.7] | 40% | $12.1k | $46 |
| V1 | Yes | 18,775 / 6,038 | +5.9% [−5.1, 16.8] | +4.9% [1.3, 8.5] | 46% | $986 | $48 |
| V2 | No | 32,419 / 6,496 | +0.7% [−5.6, 6.9] | +0.3% [−0.9, 1.5] | 38% | $50.2k | $160 |
| V2 | Yes | 5,612 / 2,369 | +3.4% [−3.7, 10.5] | +2.6% [−5.5, 10.7] | 41% | $1,986 | $52 |

**Complete baskets only**
- V1 No −0.07% [−0.32, 0.18].
- V1 Yes +2.3% [0.5, 4.2] ($-weighted +0.15%).
- V2 No −0.34% [−0.42, −0.26].
- V2 Yes +12.6% [−1.7, 26.9] ($-weighted +0.95% [0.22, 1.68]).

**Splits**
- Sweep vs spread-out, Yes basket: V2 +9.9% [−1.2, 20.9] vs −6.1% [−10.6, −1.6]; V1 +4.6% [−0.6, 9.9] vs +7.6% (n.s.).
- 3-leg sets, No basket: V2 −11.2% [−15.1, −7.2]; V1 −12.1%.
- Sports, No basket: V2 −10.9%; V1 −12.5%.
- Requiring a net edge at the signal of at least 2c lifts Yes to V2 +10.8% [−2.6, 24.1] and V1 +17.8% [−4.3, 40.0]. It is never significant.
- F = 10 s: Yes +17.6% [−1.3, 36.5] on 494 sets (74% complete); No −0.5% [−3.9, 3.0].

### 3.3 Who captures them

| | V1 (fee-free) | V2 design (net of fees) |
|---|---|---|
| set events / wallets | 724,546 / 211,672 | 290,331 / 53,365 |
| $ traded / PnL per $ | $1.62B / +0.25% [−0.18, 0.67] | $466M / +0.36% [−1.86, 2.58] |
| No-basket events | $859M, +0.54% [0.21, 0.88] | $201M, −0.22% [−1.66, 1.22] (gross +$53k, fees −$492k) |
| Yes-basket events | $23.6M, −9.1% [−13.9, −4.2] | $29.6M, +6.6% [−9.2, 22.4] |
| arbitrage-like wallets | 2,369: $743M, +$2.55M | 1,245: $201M, +$1.20M (fees −$0.55M) |
| top-10 wallets' share of set $ | 30% | 36% |
| median time to assemble (No / Yes) | 10 s / 62 s | 3 s / 62 s |
| closer at the start is a set-event wallet (No / Yes) | 90% / 82% | 96% / 92% |
| next closer after the start: median (p10–p90), No / Yes | 6 s (2–112) / 6 s (2–92) | 10 s (2–136) / 9 s (2–166) |
| … and it is a set-event wallet | 81% / 73% | 88% / 84% |
| closed while the gap was still visible | 80% / 80% | 79% / 77% |

V1 closers are measured over every θ = 0 episode. V2 closers are measured over the acted episodes of the base rule (58,527 No, 10,533 Yes).

## 4. Q2: nested ladders

| type | markets | families | $ traded | validation pairs | impossible-outcome rate |
|---|---|---|---|---|---|
| date ("by <date>") | 7,130 | 2,021 | $3.91B | 5,325 | 0.21% |
| ou (O/U lines) | 400,839 | 111,529 | $2.00B | 994,412 | 0.003% |
| spread | 91,891 | 33,435 | $1.22B | 153,947 | 0.004% |
| strike_up ("above $X") | 154,697 | 13,966 | $0.96B | 906,209 | 0.0002% |
| path_up ("reach / hit (HIGH)") | 14,931 | 2,303 | $0.71B | 40,513 | 0.03% |
| path_dn ("dip / hit (LOW)") | 14,736 | 2,339 | $0.45B | 39,539 | 0.04% |
| plus ("N+ stat") | 18,444 | 6,352 | $0.03B | 20,375 | 0.01% |

**Coverage and episodes**
- A pair can be priced 15–43% of family-time in V1 and 10–44% in V2.
- Episodes at θ = 0: 22,730 in V1. In V2 design, per day: O/U 61, spread 24, date 24, strike 20, path_up 15, path_dn 12, plus 1.9.
- Median size 1–5c, 90th percentile 8–35c; 61–93% end by expiry.

Pair trades (design; base latency, θ = 0, net signal > 0):

| era | scope | trades / families | return per $ [CI] | $-weighted [CI] | median hold | stake/day | profit/day |
|---|---|---|---|---|---|---|---|
| V1 | all types | 1,589 / 622 | +8.0% [0.6, 15.4] | +4.6% [−0.4, 9.6] | 1.1 d | $114 | $5.3 |
| V1 | paths | 99 / 48 | +7.3% [0.4, 14.2] | +2.9% [0.1, 5.8] | 9.1 d | $7.5 | $0.2 |
| V2 | all types | 697 / 382 | +15.2% [1.2, 29.2] | +2.1% [−0.8, 5.0] | 0.15 d | $348 | $7.4 |
| V2 | paths | 128 / 66 | +17.7% [6.9, 28.5] | +11.4% [4.1, 18.6] | 9.4 d | $56 | $6.3 |

**By type**
- V1: date +13.1% [4.5, 21.7] (84 families), path_dn +18.8%, strike_up +17.0% (n.s.), O/U +1.2%, spread −0.5%.
- V2: path_up +19.3%, path_dn +16.0%, spread and strike +15–17% (n.s.), O/U +2.5%, date +0.2%.
- In V2, 9 "plus" trades at +571% carry half of the all-types mean; without them it is about +7.9%.
- 3–8% of pairs paid 2 (the outcome landed between the lines).
- The audit in §6.4 shows that one mis-parsed family made 76% of V1's ladder profit.

## 5. Q3: early life

Calibration on pit mids:

| anchor | V1 Yes bias, pp [CI] | V1 slope b | V2 Yes bias, pp [CI] | V2 slope b |
|---|---|---|---|---|
| 10 min | +3.7 [3.2, 4.2] | 0.96 | +0.8 [0.0, 1.6] | 1.04 |
| 1 h | +3.0 [2.7, 3.4] | 1.08 | +0.6 [0.1, 1.0] | 1.16 |
| 6 h | +2.1 [1.5, 2.6] | 1.04 | +0.1 [−0.7, 0.9] | 1.06 |
| 24 h | +1.4 [0.9, 1.8] | 1.04 | +0.6 [0.0, 1.2] | 1.05 |
| 3 d | +1.3 [0.7, 1.8] | 1.05 | +1.5 [−1.3, 4.3] | 0.99 |
| 7 d | −0.1 [−0.9, 0.7] | 1.00 | +0.5 [−3.0, 4.0] | 1.07 |

**Sample at 1 h:** V1 109,503 markets (49,709 events), Brier 0.161 vs 0.239 for the base rate. V2 48,374 markets (7,798 events).

**Yes bias at 1 h by group (V1 | V2)**
- By question type:
  - "by <date>": +5.6 [4.1, 7.0] | +5.9 [0.9, 11.0].
  - Other Yes/No questions: +2.8 [2.4, 3.1] | +0.5 [0.0, 0.9].
- By category:
  - "other": +6.3 [5.4, 7.2] | +2.6 (n.s.).
  - politics: +3.7 [2.4, 5.0] | +6.7 (n.s.).
  - culture: +3.5 [2.6, 4.4].
  - weather: +2.4 [1.9, 2.8] | −0.1 [−0.5, 0.3].
  - crypto_other: +1.8 [1.1, 2.6] | +2.8 [1.0, 4.7].
  - sports: +1.2 [0.4, 2.0] | +0.7 (n.s.).

**By year (V1, 1 h):** 2024 +5.1 [3.9, 6.4], 2025 +2.8 [2.1, 3.5], 2026 +2.8 [2.4, 3.2]. V2 is +0.6.

**Window-VWAP artifact.** Using window-VWAP prices makes young markets look under-confident: the slope is 0.61 on a fixed V1 panel where 54% of decisions lack a pit mid. This is the same artifact the calibration study found; on pit mids the slopes are about 1.

**Rule scan** (pooled V1 2025+ and V2 design, the "all" group):

| rule | return per $ |
|---|---|
| fade | −9.8% to −15.5% |
| follow | −0.2% to −2.8% |
| buy Yes longshots | −8% to −45% |
| buy No on all Yes/No | −0.9% to +2.7% (n.s.) |
| buy No on "by <date>" | +1.9% to +3.7% (n.s.) |
| buy No on longshots | −0.6% to +2.1% |

Over 456 cells in total, four were selected:

| cell (buy No) | n / events | return per $ [CI] | t | V1 2025+ / V2 | stake/day (V2) |
|---|---|---|---|---|---|
| 2–5c at 1 h, all | 8,190 / 5,043 | +0.77% [0.28, 1.27] | 3.05 | +0.78% / +0.76% | $1,085 |
| 2–5c at 1 h, neg-risk | 7,023 / 4,195 | +0.82% [0.33, 1.30] | 3.30 | +0.78% / +0.92% | $760 |
| 2–5c at 1 h, weather | 4,198 / 2,922 | +1.11% [0.52, 1.71] | 3.64 | +1.41% / +0.68% | $690 |
| 2–5c at 24 h, binary | 423 / 355 | +2.19% [1.17, 3.21] | 4.21 | +2.36% / +0.72% (34 events) | $73 |

On pit-only decisions these cells were already weak in design: about 0 overall, weather +0.8% (t 2.2).

## 6. The test (pre-registered, touched once)

**Pass bar, set in advance:** at least 50 distinct events, the 95% CI lower bound of the mean net return per $ above 0, and a $-weighted mean above 0.

**Run log** (also in the `13_test.py` header):
- The first run crashed in the descriptive who-query before any number was printed. The query was fixed and the evaluation rerun on the same engine outputs.
- A run-dependent category pick in the report helpers moved a few Q1 trades between runs. It was fixed (most common category among the legs) and rerun: Q1-yes moved from −1.09% to −1.07%. Rules and bar were unchanged.
- The header still quotes the design numbers as they stood at the freeze; they differ from §3–4 by at most 0.4 pp.

### 6.1 Results (`results/test_results.csv`)

| rule | opportunities (per day) | events | return per $ [CI] | $-weighted [CI] | median hold | stake/day | profit/day | pass |
|---|---|---|---|---|---|---|---|---|
| Q1-yes: Yes basket, θ = 0, net > 0 | 7,182 (78) | 3,154 | −1.07% [−4.61, 2.48] | −5.9% [−12.7, 0.9] | 0.14 d | $2,781 | −$164 | no |
| Q1-yes-sweep: the same, sweeps only | 3,248 (35) | 1,748 | +5.28% [−0.78, 11.34] | −2.4% [−15.8, 11.1] | 0.42 d | $1,173 | −$28 | no |
| Q1-no: No basket, converted | 29,823 (324) | 9,661 | −5.26% [−8.05, −2.47] | +0.13% [−0.92, 1.19] | 0.15 d | $23,007 | +$30 | no |
| Q2-pairs: every ladder type | 782 (8.5) | 371 | +11.73% [7.68, 15.78] | +6.25% [0.36, 12.15] | 0.83 d | $359 | $22 | **yes** |
| Q2-path: path ladders | 109 (1.2) | 52 | +15.87% [7.12, 24.61] | +13.5% [4.9, 22.1] | 9.9 d | $29 | $4.0 | **yes** |
| Q3-a: No at 2–5c, 1 h, all | 3,190 (35) | 2,459 | +0.47% [−0.11, 1.06] | +1.41% [0.63, 2.19] | 2.2 d | $1,109 | $15.6 | no |
| Q3-b: the same, neg-risk | 2,920 | 2,322 | +0.60% [0.01, 1.19] | +1.18% [0.39, 1.97] | 2.3 d | $772 | $9.1 | **yes** |
| Q3-c: the same, weather | 2,770 | 2,177 | +0.64% [0.04, 1.24] | +0.99% [0.09, 1.89] | 2.3 d | $672 | $6.7 | **yes** |
| Q3-d: No at 2–5c, 24 h, binary | 31 | 25 | −0.56% [−7.14, 6.02] | +2.3% [0.8, 3.9] | 5.5 d | $55 | $1.3 | no |

**Splits** (`test_by_group.csv`, descriptive)
- Q1-yes: complete baskets −0.29% [−0.88, 0.30]; partial −1.6% [−7.4, 4.2] ($-weighted −7.8%); sports −5.2% [−7.7, −2.7] on 2,153 sets.
- Q1-no: complete −0.30% [−0.48, −0.12]; partial −7.7% [−11.8, −3.5].
- Q2 by type: date +14.4% [8.0, 20.8]; strike_up +33.8% [10.6, 57.1]; path_up +16.6%; path_dn +14.9%; O/U +5.2% [0.4, 10.1] ($-weighted +0.4%); spread +6.5% (n.s., $-weighted −0.2%).
- Q3-a: 2,770 of its 3,190 trades are weather.

### 6.2 Who already trades it

| rule | closer at the start: set wallet / distinct / top-10 share | next closer after the start: median latency / closed while visible / distinct / top-10 / set wallet |
|---|---|---|
| Q1-yes | 58% / 1,494 / 32% | 5 s / 91% / 2,125 / 21% / 54% |
| Q1-yes-sweep | 61% / 504 / 51% | 5 s / 93% / 1,082 / 32% / 53% |
| Q1-no | 71% / 3,365 / 40% | 6 s / 89% / 5,754 / 27% / 67% |
| Q2-pairs | 33% / 306 / 42% | 12 s / 86% / 377 / 30% / 36% |
| Q2-path | 17% / 22 / 86% | 15 s / 79% / 35 / 72% / 24% |

"Set wallet" means a wallet with a V2 design-window set event, so this is measured out of sample.

For Q3, the takers buying the same token in the hour after each decision put in $75 per trade (Q3-a; 1,035 wallets, top 10 = 47% of the $), $48–52 per trade for Q3-b and Q3-c, and $587 for Q3-d (71 wallets).

### 6.3 Post-hoc checks (`14_test_robustness.py`; not part of the bar)

**Q1 never turns positive**
- Doubled fees: Yes −2.5%, No −6.0%.
- Worst fill prices: Yes −1.7%.
- Fast latency (5 s / 10 s): Yes +0.2% [−2.9, 3.2], No −3.4% [−6.0, −0.8].
- Slow latency: Yes +2.4% [−5.6, 10.3].
- Sweep subset at fast latency: +6.1% [0.0, 12.2] but $-weighted −4.2%.
- By month, Yes: −1.5%, −2.7%, +1.7%.

**Q2-pairs, as registered**
- Doubled fees: +10.7% [6.7, 14.7].
- Worst prices: +11.2%.
- Fast: +9.2% [5.8, 12.6]. Slow: +12.6% [8.5, 16.6]. There is no latency decay; nobody races for these.
- Clustered by event (161 events): [7.4, 16.1].
- By month: Jul +19.0%, Aug +6.6%, Sep +7.5%; all CIs above 0.
- The top 5 families made 86% of the $ profit. Without them: +8.4% [5.3, 11.4], $-weighted +1.2%.

**Q3-b / Q3-c**
- Doubled fees: +0.44% [−0.15, 1.03] and +0.48% [−0.12, 1.07].
- Pit-only decisions: −0.26% and −0.37%.
- Positive only in July (+1.1–1.2%).
- These are fragile.

### 6.4 The parse audit

I read the most profitable Q2 test families and found two defects in `04_families.py`.

**Defect 1: year mis-inference**
- When a question has no year, the parser takes the first occurrence of the date on or after (resolution − 7 days).
- A Yes that resolves more than 7 days after its deadline therefore jumps a year. "US x Iran Effective Ceasfire by July 31?" resolved on Aug 12 and was read as July 31, 2027, so its pairs were reversed.
- Scope: 33 markets in 22 families, all of them active geopolitical ladders.

**Defect 2: a unit typo**
- "…valuation hit (HIGH) $250 by July 31?" (meaning $250B) was paired against "$225B" the wrong way round.

**What the bad pairs were**
- These pairs pay 0 if the outcome lands between the two lines, so they are bets, not arbitrages. They happened to pay.

**Audit rule** (re-parse both questions)
- Infer the missing year from max(first fill − 1 d, resolution − 60 d).
- Reject a path/strike pair where exactly one number carries a K/M/B/T unit and the two numbers differ by more than 10×.

| | flagged trades / families | flagged share of $ profit | audited result |
|---|---|---|---|
| Q2-pairs, test | 147 / 5 | 59% | 522 trades, 369 families: +9.6% [5.8, 13.4], $-weighted +3.2%; $9.1/day profit, $290/day stake. Doubled fees: +8.6% [4.8, 12.3]; by event: [5.6, 13.6] |
| Q2-path, test | 2 / 1 | 9% | 81 trades, 52 families: +16.1% [6.9, 25.2], $-weighted +13.6%; $3.6/day |
| Q2-pairs, V1 design | 502 / 1 ("Iran x Israel/US conflict ends by April 15?" read as 2027) | 76% | +2.6% [0.3, 4.9], $-weighted +1.5% |
| Q2-pairs, V2 design | 6 / 2 | ~0% | unchanged (+15.4%) |

**Audited Q2 by type (test)**
- date +5.9% [1.4, 10.4] (41 families, $-weighted +4.9%).
- strike_up +33.8% [10.6, 57.1] ($-weighted +20.8%).
- path_up +16.9%; path_dn +14.9%.
- O/U +5.2% ($-weighted +0.4%); spread +6.5% (n.s.).
- The dollars are in non-sports ladders. The sports lines (O/U, spreads) earn per trade but not at size.

**Conclusion:** a small, real structural edge, but not worth capital at the measured capacity.

## 7. Robustness (design)

- **Freshness F = 10 s vs 60 s.** The opportunity set shrinks (V2 Yes trades fall from 5,612 to 1,250) and completion rises (41% → 74%), but every conclusion holds and nothing becomes significant.
- **Latency and price.**
  - Q1 has no latency at which the 3-leg or sports sets turn positive.
  - Ladders do not decay between 15 s and 90 s, and worst fill prices cost less than 1 pp.
- **Fees.**
  - In V1 the measured V2 fee is charged on top of a fee-free era. That makes V1 Yes complete baskets +2.3% after fees even so, but $-weighted only +0.15%.
  - V1 set-event wallets made +0.54% on No baskets with no fees. In V2 the fee turns the same activity into −0.22%.
- **Clustering.** Q2 clustered by event rather than family barely moves the CI.
- **Trend.**
  - The V1 early-life Yes bias halves from 2024 (+5.1 pp) to 2026 (+2.8 pp), and V2 is +0.6 pp.
  - Neg-risk No over-rounds were more frequent in V2 (37.5% vs 23.2% of time), but the fee absorbs them.

## 8. Limitations

- **Real-fill execution.** The model assumes we would have taken the next real fill on each leg, ahead of the taker who actually took it. The order book is not observed, only fills.
- **Thin markets.** In thin ladders a "violation" can be two stale prints; the next-fill rule requires real liquidity but not that the quote existed when we arrived.
- **Conversion.** No-basket conversion is assumed instant and free (gas ignored).
- **V2 censoring.** Markets resolving after 2026-10-10 are excluded. This trims long-dated ladders and early-life markets; Q3 controls for it, Q2 does not.
- **Parser.** The ladder parser has known defects (§6.4). The audit catches two failure modes, not every possible one. The engines were not rerun on a corrected parser.
- **Grouping uses resolution time.** Chain-only sports lines without an event id are grouped into families partly by resolution time (within 6 h). This is used only for grouping, never for payoff, but production needs game metadata instead.
- **Wallet PnL.** It excludes transfers and conversions that are not on the tape, so single-wallet PnL is noisy.
- **Single regime.** The test window is 3 months of one regime (V2 fees).

## 9. Multiple testing

**Design cells scanned**
- Q1: 216 cells (2 baskets × 4 triggers × 3 latencies × 3 signal filters × 3 runs: V1, V2, V2 at F = 10 s) plus 30 margin cells = 246.
- Q2: 228 cells (types plus ALL and PATH × triggers × latencies × signal filters × 2 eras) plus 76 margin/category cells = 304.
- Q3: 456 cells.
- Total about 1,000, plus descriptive splits.

**Registered and passed**
- 9 rules were registered. Q1-yes-sweep and Q2-path were exploratory; Q1-no was registered although it had already failed in design.
- Under independence about 0.2 false passes would be expected.
- 4 rules passed: two nested ladder rules, and two nearly identical weather rules.
- Bonferroni for 9 one-sided tests needs z > 2.77:
  - Ladders pass: t = 5.7 registered, 4.9 audited; paths t = 3.6.
  - Weather longshots do not: t = 2.0–2.1.

## 10. Production spec

Everything below is written against the production `trades` table (`time, block_number, tx_hash, log_index, address, role, direction, usd_amount, token_amount, price, condition_id, nonusdc_side, market_id, event_id`) and `polyscanner_marketresolution`.

**Common definitions**
- Maker rows only: `role = 'maker'`.
- p1 = `price` if `nonusdc_side = 'token1'`, else `1 − price`.
- The fill is an **ask** if `(direction = 'SELL') = (nonusdc_side = 'token1')` (maker short token1); otherwise it is a **bid**.
- Fresh price = the last p1 on a side with `time > t − 60 s`.
- win1 = 1 if `payout_numerators` = [1, 0], 0 if [0, 1]; anything else is void.
- fee(p, cat) = k[cat]·p·(1 − p) per token, with k as in §1. Re-estimate monthly from the V2 fee field.

**P1. Neg-risk set monitor (information only)**
- Set: markets that share `neg_risk_market_id`. Current legs: created and with no resolution row.
- Dead leg: last p1 < 0.05 and no maker fill for 1 h. A dead leg is priced at its last p1.
- Yes side: S_ask = Σ fresh ask over current legs (every leg must be fresh or dead). net_yes = 1 − S_ask − Σ fee(ask).
- No side: S_bid = Σ fresh bid over legs with a fresh bid (k ≥ 2). net_no = S_bid − 1 − Σ fee(1 − bid).
- Episode log: start and end, max deviation, whether it ended by a correcting fill or by expiry, and whether it was a sweep (legs within 2 s).
- Update on every maker fill of a leg (or a 5 s tick), with daily rollups.
- API:
  - live S_ask / S_bid / net values and per-leg staleness per set;
  - per category per day: share of time under or over by 0.5c and 2c, episodes per day, median duration.
- Wallet label "set arbitrageur": at least 5 set events (≥ 3 legs of one set entered within 1 h) and at least 30% of the wallet's volume, with set PnL net of fees.
- **Not a trading signal.** Out of sample a 45 s taker loses, and closers act within 5–6 s.

**P2. Ladder monotonicity monitor (paper trading only)**
- Build families with the `04_families.py` parsers, re-run daily on new markets, with two fixes:
  - Missing year: the first occurrence on or after max(first fill − 1 d, resolution − 60 d); first fill − 1 d while unresolved. Prefer the catalog `end_date` when there is one.
  - Reject a path/strike pair when exactly one number has a K/M/B/T unit and the two numbers differ by more than 10×.
- Pairs: nested pairs within a family (at most 400 per family). Date and path pairs must have been listed within 7 days of each other.
- Signal: dev = bid1(strict) − ask1(loose), both fresh within 60 s, and net = dev − fee(1 − bid1(strict)) − fee(ask1(loose)) > 0.
- Paper trade: 45 s after the signal, buy No on strict and Yes on loose at the next real fill on each side within 60 s. Size = the smaller of the two fills. Hold to resolution.
- Expected, from the audited test: +9.6% per $ per trade, $-weighted +3%, about 6 trades a day, about $290 a day staked, about $9 a day profit; path ladders about +16%, about $4 a day.
- API: live violations (family, legs, deviation, net, sizes, fill ages) and paper PnL.
- Alert when the 30-day $-weighted paper return falls below 0.

**P3. Young-market Yes-bias flag (information only)**
- For binary Yes/No markets, by age since the first maker fill, show the expected Yes overpricing:
  - V2 (current regime): +0.8 pp at 10 min, +0.6 pp at 1 h, about 0 at 6 h, +0.6 pp at 24 h.
  - "…by <date>?" questions: +5.9 pp at 1 h.
  - The V1 history (+3.0 pp at 1 h) is shown as context only.
- Recompute monthly from resolved markets (pit mids).
- No trade.

**P4. Strategy status**
- Nothing to deploy with capital.
- Optional paper watch: buy No at 95–98c on weather Yes/No markets 1 h after the first fill (test +0.64% [0.04, 1.24], about $7 a day). Alert only if the 90-day mean is above 0 with t > 3.

## 11. Reproduce

Run from `/home/aula/apps/polyscanner`:

```
sh research/structure_v2/run_all.sh                     # every step except the test
sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp -e OMP_NUM_THREADS=1 -e STRUCT_TOUCH_TEST=1 \
  -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
  polyscanner-research python3 /research/structure_v2/13_test.py     # then 14_test_robustness.py
```

| script | what it does | runtime (loaded host, 2 threads) |
|---|---|---|
| 01_markets.py | market dictionary (V1 ∪ V2), neg-risk set keys | ~5 min |
| 02_tape.py v1 / v2 | compact maker tape, tape stats, V2 block map | 11 / 4 min |
| 03_fees.py | V2 taker fee schedule (design window) | ~5 min |
| 04_families.py | ladder families from question text, validation | ~5 min |
| 05_group_tape.py v1 / v2 | tape re-bucketed by set / family | 8 / 3 min |
| 06_sets.py v1 all / v2 design (+ STRUCT_FRESH=10), 2 shards | Q1 engine | 24 / 7 / 6 min |
| 07_sets_report.py | Q1 tables (sets_*) | 3 min |
| 08_ladders.py v1 all / v2 design, 2 shards | Q2 engine | 10 / 5 min |
| 09_ladders_report.py | Q2 tables (ladders_*) | 2 min |
| 10_early_tape.py v1 / v2 | Q3 anchor snapshots | 30 / 9 min |
| 11_early.py | Q3 calibration and rule scan (early_*) | ~5 min |
| 12_arbitrageurs.py v1 v2 | who trades sets (arb_*) | ~17 min |
| 13_test.py (STRUCT_TOUCH_TEST=1) | the test: engines on the test window, then evaluation | 20 + 8 min |
| 14_test_robustness.py (STRUCT_TOUCH_TEST=1) | post-hoc checks and the parse audit | 4 min |

- **Cache:** `cache/` keeps 935 MB (gitignored): markets, groups and families, tape stats, engine outputs, early-life panels, set events. With it, scripts 07, 09 and 11–14 rerun without the engines. The compact tapes and group tapes were deleted; 02 and 05 rebuild them, which is needed only to rerun the engines.
- **Results:** `results/` holds 37 CSVs (0.5 MB): markets_*, families_*, fee_*, sets_*, ladders_*, early_*, arb_*, test_results, test_by_group, test_robustness.
