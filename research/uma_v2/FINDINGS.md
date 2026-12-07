# FINDINGS — UMA v2: after a ProposePrice, before the on-chain resolution — is buying the proposed outcome profitable?

Study `research/uma_v2/`.

- **Data:**
  - 5.34M Optimistic Oracle events: ProposePrice / DisputePrice / Settle for Polymarket's UMA CTF adapter (std), the neg-risk side (nr) and the old adapter; 2026-04-27 → 10-11 (`01_fetch.py`).
  - The favorites_v2 per-second maker tapes and market table.
  - The V2 chain fills (`trades_v2`).
- **Periods:**
  - DESIGN = proposals 2026-04-28 → 06-30, markets resolved by 07-10 16:00.
  - TEST = proposals 07-01 → 09-30, resolved by 10-10 16:00. Touched once (about 2026-10-11 19:51–19:58 UTC); the frozen pre-registration is the header of `08_test.py`. The oracle-event descriptives (`04_describe.py`: liveness, dispute and flip rates) were computed on both periods before the freeze; they contain no prices or returns.
- **Statistics:** CIs are 95%, clustered by event, with the SE floored at the fair-price null SE; category × resolution-day clusters are the check. Returns are per $1 staked, held to the chain resolution, paid by the market's **final** outcome (later flips and 50/50s included).

## Executive summary
1. **Verdict: no edge.**
   - Design: 0 of 264 cells (4 delays × 6 caps × 11 groups) passed the fixed bar.
   - Test: all 3 registered rules fail. R1 (+45 s, limit at 0.99): +9.3% [−1.1, +19.6]. R2 (0.995): +8.1% [−0.8, +16.9]. R3 (no cap): +1.20% [−0.04, +2.44].
   - Full test grid: 0 of 264 cells have a CI above zero.
2. **A proposal carries information, but almost none of it reaches a +45 s buyer.**
   - The proposed outcome wins 99.95% of the time (standard adapter: undisputed proposals never flipped).
   - But 49% of proposals arrive with the token already at ≥0.995, and 66% at ≥0.99.
   - The cheaper cases are cheap only because their last trade is 1.3–2.6 h stale.
3. **Bots watch the oracle.**
   - The first buyer of the proposed outcome comes a median 10 s (design) / **3 s** (test) after the proposal block.
   - Only 8–10% of proposals see any buy within 5 s, and 12–14% within 60 s.
   - The top-10 wallets (median latency 2–7 s) pay 0.994–0.995 on average. The top 50 take 60–65% of the post-proposal flow.
4. **The money moves before the proposal, not after.**
   - Takers bought $123M (design) / $155M (test) of the eventual proposed outcome in the 5 minutes *before* the proposal block.
   - Only $33M / $38M was bought in the 30 minutes after.
5. **At +45 s there is almost nothing to buy.**
   - Only 3.8% (design) / 2.2% (test) of proposals get any taker buy in the next 2 minutes, at a median 0.999.
   - With a cap at 0.99: 0.38% / 0.27% of proposals.
6. **What is still cheap after a proposal is mostly what gets disputed.**
   - Every losing filled trade was disputed after entry: 77 of 79 in design (the other 2: one 50/50 and one not disputed), 174 of 174 in test (31 of them ended 50/50).
   - Filled trades lose 0.46–0.48% of the time (no cap), vs ~0.05% for proposals overall: adverse selection — whoever sells to you after a proposal often knows it is contested.
7. **The positive test means are lottery tickets.**
   - In R3 the top 10 fills supply 100% of the summed return: buys at 0.01–0.12 in thin markets, $1–13 available each.
   - 86% of R3 fills (at ≥0.995) earn +0.05%. Without the 42 fills under 0.50, R3 is ≈ +0.10% per trade.
   - In design the same <0.50 bucket won only 16.7% of the time.
8. **Lock-up, return per day and capacity.**
   - Proposal → on-chain resolution, undisputed: standard adapter median 2.0 h (design) / 0.93 h (test); neg-risk 2.1 / 2.0 h; crypto ~12–19 min; weather 18–66 min. Disputed: days.
   - R3 holds 0.6 h (design) / 2.0 h (test) at the median.
   - Capacity (taker buys within +1c of the entry in the first hour): R3 $317k/day (design) / $180k/day (test) summed over all fills, but only $35–37 per trade at the median. R1: $85k / $32k per day, $40–50 per trade.
   - Return per day of locked capital is dominated by the outliers (test R3: +14%/day [−0.5, +29]).
9. **Disputes.**
   - 0.15% (design) / 0.11% (test) of proposals are disputed; politics up to 3.2%.
   - The median dispute comes 12–14 min after the proposal.
   - Disputed proposals end differently from what was proposed 29% / 48% of the time. 50/50 proposals are ~1.1–1.2%.
10. **Multiple testing.** 264 design cells; 3 registered rules (nested: cap 0.99 ⊂ 0.995 ⊂ 1.0); 13 diagnostics; the full test grid (264 cells) is descriptive only.

## 1. Data and mapping (`02_proposals.py`; `match_rates.csv`, `match_nr_outcomes.csv`)
- **Requests.** A request = (requester, ancillary hash, request_ts), with ≤ 1 proposal, ≤ 1 dispute and a settle. A re-request after a dispute is a new request for the same question. Re-proposals: 1,303 std, 331 nr.
- **Standard adapter.** ancillary_hash = question_id: 2,071,875 of 2,072,097 proposals mapped (99.99%); 865,019 of them to a traded market (831,820 non-up/down).
- **Neg-risk side.** Exact title match among neg-risk markets alive at the question's first proposal (first fill ≤ proposal ≤ resolution):
  - unique: 357,444 questions (357,650 proposals, 60%) — kept;
  - ambiguous: 13,652 — dropped;
  - only untraded markets alive: 222,105;
  - no text match: 3,961; no title: 2,293.
- **Old adapter (OOv2).** 12 of 59 proposals mapped.
- **Price semantics, verified** (settle price vs chain outcome; `describe_semantics.csv`):
  - std: 1 → token1 wins (341,232 of 341,232); 0 → token2 (474,044 of 474,044); 0.5 → [1,1] payout (9,208 of 9,208). Zero mismatches.
  - nr: 352,909 agree, 146 disagree (0.04%) — title-mapping noise.
  - −5.79e58 (int256 min, UMA "ignore"): the request is dropped and re-requested.
  - The market's on-chain resolution follows the OO settle by a median 26 s.
- **Tradable proposals** (0/1 outcome, traded non-up/down market): 319,789 in design, 772,956 in test.

## 2. Liveness, lock-up, disputes (`04_describe.py`)
**Lock-up, proposal → market resolution, undisputed:**

| requester | liveness median | to resolution, design: median (p90) | to resolution, test: median (p90) |
|---|---|---|---|
| std | 30 min (p10 10 min, p90 2 h) | 2.0 h (3.6 h) | 0.93 h (2.0 h) |
| nr | 1 h (design) / 2 h (test) | 2.1 h | 2.0 h |

- By category (test, undisputed): crypto_other 12 min; weather 18 min; sports / other / politics / culture / economics ~2.0 h.
- Disputed std proposals: median 2.9 days to resolution in design. In test the median is 3.6 h, because the market resolves via the re-proposal (p90 3.6 days).

**Disputes (`describe_disputes.csv`):**
- Dispute rate: 0.15% (design, 322,759 proposals) / 0.11% (test, 778,677).
- By group: std politics 3.2% / 0.87%; std other 0.37% / 0.30%; std sports 0.06% / 0.14%.
- Median time to dispute: 14 / 12 min.
- Flips: disputed proposals end with a different outcome 29.2% (472) / 48.2% (819) of the time. Undisputed: std 0 flips; nr 0.04–0.05% (mapping noise).
- 50/50 proposals: std 1.2% / 1.1%.

## 3. The reaction — how the proposed token trades around the proposal block (`reaction_*.csv`)
**Design** (319,697 proposals):

| last price before the proposal | share | won | median age of that price | first trade ≥0.99 within 5 s / 15 s / 60 s / 10 min | median price at +45 s |
|---|---|---|---|---|---|
| ≥0.995 | 48.9% | 100.0% | 21 min | 18% / 29% / 41% / 67% | 0.999 |
| 0.990–0.995 | 17.5% | 99.98% | 3 min | 17% / 30% / 43% / 79% | 0.990 |
| 0.97–0.99 | 12.4% | 99.95% | 5 min | 16% / 28% / 39% / 78% | 0.990 |
| 0.90–0.97 | 3.8% | 99.88% | 78 min | 19% / 33% / 44% / 77% | 0.951 |
| 0.50–0.90 | 5.5% | 99.83% | 94 min | 15% / 26% / 34% / 71% | 0.760 |
| <0.50 | 2.2% | 99.12% | 2.2 h | 16% / 26% / 34% / 70% | 0.400 |
| no trade before | 9.8% | 99.92% | – | 21% / 32% / 38% / 76% | 0.999 |

**Test** (772,956 proposals). Same columns; the shares now include more stale, cheap markets:

| last price before the proposal | share | won | median age of that price | first trade ≥0.99 within 5 s / 15 s / 60 s / 10 min |
|---|---|---|---|---|
| ≥0.995 | 48.4% | 100.0% | 39 min | 22% / 31% / 44% / 72% |
| 0.990–0.995 | 11.1% | 99.98% | 27 min | 33% / 41% / 55% / 85% |
| 0.97–0.99 | 10.0% | 99.97% | 44 min | 29% / 37% / 49% / 83% |
| 0.90–0.97 | 6.3% | 99.97% | 1.9 h | 37% / 43% / 53% / 82% |
| 0.50–0.90 | 12.8% | 99.92% | 2.1 h | 39% / 43% / 50% / 78% |
| <0.50 | 5.0% | 99.66% | 2.6 h | 40% / 45% / 50% / 74% |
| no trade before | 6.5% | 99.61% | – | 68% / 71% / 74% / 89% |

- **Stale last prices persist.** Share of proposals whose last trade is still below 0.99:

  | offset | at T | +45 s | +10 min | +1 h |
  |---|---|---|---|---|
  | design | 26.5% | 22.0% | 16.3% | 14.1% |
  | test | 36.4% | 31.4% | 28.4% | 27.2% |

  These are stale prints, not executable asks.
- **Taker buys of the proposed token in the window after the proposal** (design / test):
  - (0, 5 s]: $4.4M / $9.9M
  - (5, 15 s]: $3.7M / $2.8M
  - (15, 60 s]: $2.9M / $5.0M
  - (1, 10 min]: $11.2M / $13.3M
  - (10, 30 min]: $10.9M / $6.7M

## 4. Who buys after a proposal (`06_who.py`; `who_*.csv`)

| measure | design | test |
|---|---|---|
| any buy within 5 s / 15 s / 60 s / 5 min / 30 min | 8.3% / 12.3% / 13.8% / 19.0% / 23.1% | 10.4% / 11.4% / 12.1% / 13.9% / 15.2% |
| first buyer after the block: median (p10, p90) | 10 s (2 s, 9.4 min) | 3 s (1 s, 4 min) |
| top-10 / top-50 wallets' share of 10-min post-proposal USD | 33% / 60% | 37% / 65% |
| top-10 wallets' median latency | 52 s | 3 s |
| top-10 wallets' USD-weighted VWAP | 0.9935 | 0.9953 |

- **The largest wallets** have median latencies of 2–7 s. One test wallet bought after 53,008 proposals (median 2 s, at 0.997).
- **Proposers.** 1 (design) / 2 (test) of the top-50 wallets are also proposer addresses; one bought $0.9M after its own 47 proposals (median 63 s, at 0.984). Overall the proposer-address USD share is ≈ 0, but a proposer trading through a different proxy would not show.

## 5. Design scan (`07_design.py`; `design_rules.csv`, `design_candidates.csv`)
**The rule.**
- Decision time t = proposal block + delay (15 / 45 / 120 / 600 s); no dispute before t.
- A limit buy of the proposed token at cap c, filled on taker-buy seconds in (t, t+120 s] with VWAP ≤ c.
- The fill is floored at the token's last trade before t − 5c.
- Fee θ(category, month)·(1−q), measured per month by `03_fees_month.py` (fill-weighted θ: sports 0.030 → 0.042 in July → 0.051 in August; crypto 0.065–0.071; weather 0.047–0.049; politics / other 0.016–0.035, which mixes in fee-free markets).

**Pooled, +45 s:**

| cap | fills | clusters | mean buy price | won | net r [95% CI] |
|---|---|---|---|---|---|
| 0.95 | 213 | 151 | 0.786 | 78.9% | −5.5% [−44, +33] |
| 0.97 | 267 | 188 | 0.823 | 82.0% | −4.9% [−36, +26] |
| 0.98 | 360 | 243 | 0.863 | 86.4% | −3.4% [−26, +20] |
| 0.99 | 1,229 | 672 | 0.953 | 95.7% | −0.63% [−7.4, +6.1] |
| 0.995 | 1,423 | 780 | 0.958 | 96.3% | −0.44% [−6.3, +5.4] |
| none | 12,262 | 3,100 | 0.994 | 99.54% | +0.01% [−0.66, +0.69] |

- Best cell: sports, +15 s, no cap: +0.14% [−0.28, +0.56].
- Design losers: 79 distinct, 77 disputed after entry, 1 50/50.

## 6. The pre-registered test (`08_test.py`; `test_rules.csv`, `test_diagnostics.csv`, `test_scan.csv`)
- **Pass bar, per rule:** CI lower bound > 0; ≥ 50 event clusters; next-fill variant > 0.
- **Why these rules:** design passed nothing, so the brief's rule was registered as stated, at three caps.

| rule | fills (of 772,956 triggers) | clusters | buy price | won / lost / 50-50 | net r [95% CI] | Bonferroni (3 rules) | next fill | lock-up p50 / p90 | capacity per day (median per trade) | pass |
|---|---|---|---|---|---|---|---|---|---|---|
| R1 +45 s, cap 0.99 | 2,109 (0.27%) | 984 | 0.954 | 96.1% / 3.6% / 0.7% | +9.26% [−1.08, +19.60] | [−3.4, +21.9] | +9.4% | 2.03 / 2.58 h | $31.6k ($40) | no |
| R2 +45 s, cap 0.995 | 2,447 | 1,146 | 0.960 | 96.7% / 3.1% / 0.6% | +8.08% [−0.77, +16.93] | [−2.7, +18.9] | +8.2% | 2.02 / 2.51 h | $44k ($47) | no |
| R3 +45 s, no cap | 17,092 (2.2%) | 4,885 | 0.993 | 99.48% / 0.48% / 0.09% | +1.20% [−0.04, +2.44] | [−0.32, +2.71] | +1.22% | 2.03 / 2.13 h | $180k ($37) | no |

- R1's day-clustered CI is [−1.5, +20.0], its zero-fee return +9.9%, its 5-min variant +8.6%.
- R3's zero-fee return is +1.28%.

**Diagnostics** (net r [95% CI]; none passes):

| delay | cap 0.99 | no cap |
|---|---|---|
| +15 s | +4.0% [−2.4, +10.4] | +0.57% [−0.28, +1.42] |
| +2 min | +2.3% [−6.3, +10.8] | +0.32% [−0.70, +1.35] |
| +10 min | −3.0% [−30.5, +24.5] | −0.50% [−5.5, +4.5] |

R3 by group:

| group | net r [95% CI] |
|---|---|
| std | +1.33% [−0.18, +2.85] |
| nr | +0.61% [−0.41, +1.63] |
| sports | +1.64% [−0.36, +3.64] |
| other | +0.16% [−1.0, +1.3] |
| crypto_other | +0.24% [−0.72, +1.20] |
| weather | +0.16% |
| politics | +0.17% |

**Analysis after the test (descriptive, not a claim) — R3 by fill price** (net r, win rate):

| fill price | test | design |
|---|---|---|
| ≥0.995 | +0.05% (14,715 fills, 86%) | +0.07% |
| 0.990–0.995 | +0.42% | +0.80% |
| 0.97–0.99 | −0.99% | +0.73% |
| 0.90–0.97 | +3.5% | −1.3% |
| 0.50–0.90 | +5.1% | −1.0% |
| <0.50 | +445% on 42 fills, won 38% | −51%, won 16.7% |

- The top 10 test fills (0.01–0.12, thin markets, $1–13 of capacity) carry 100% of R3's summed return.
- Test losers: 174 distinct, every one disputed after entry; 31 ended 50/50.

## 7. Limitations
- **Neg-risk mapping** is by title, covering 60% of nr proposals: 0.04% outcome mismatch (noise), 13,652 ambiguous questions dropped.
- **No order book.** Fills are inferred from later taker buys. A limit order could fill against resting asks that never traded; equally, our order could lose the 2–3 s race for the fills we credit.
- **The 5c floor has no reference when the token had no earlier trade**, so some cheap test outliers are credited unfloored.
- **Fee** is the category × month average θ (fee-free markets mixed in); it is negligible at 0.99.
- **Proposer ↔ trader** linking is by identical address only.
- **Descriptives span both periods.** The oracle descriptives (dispute and flip rates) were computed on both periods before the test, without prices or returns.
- **Out of scope / small:** up/down markets (no UMA); the old adapter (12 proposals).
- **The test is 3 months long**, and both liveness and fees shifted within it (sports θ rose in July; std lock-up shortened).

## 8. Production spec
- **Strategy: nothing to deploy.** The post-proposal window is taken within seconds.
- **Worth productionizing as data, not as a signal:** the oracle state per market.
  - Store per `polyscanner_marketresolution`: `proposal_ts`, `proposed_outcome` (1 → token1, 0 → token2, 0.5 → 50/50), `liveness_end`, `disputed` (+ `dispute_ts`), `rerequests`.
  - Mapping: std by ancillary_hash = question_id; nr by exact title + market alive at the proposal, unique only.
  - Uses: a "resolving" status for the GUI, the exact lock-up for analytics, and per-category dispute / flip-rate panels (trailing 90 d).
- **Optional gauge:** the share of proposals with any taker buy at ≤ 0.99 after +45 s, and the median first-buyer latency (trailing 30 d) — a market-efficiency monitor.

## 9. Reproduce
From `/home/aula/apps/polyscanner`:

```
sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" polyscanner-research python3 /research/uma_v2/<script> [args]
```

| step | runtime |
|---|---|
| `01_fetch.py` | the coordinator's (RPC, ~70 min with 4 workers); do not rerun casually |
| `02_proposals.py` | 15 min |
| `03_fees_month.py` | 6 min |
| `04_describe.py` | < 1 min |
| `05_reaction.py design` | 3 min |
| `06_who.py design` | 1 min |
| `07_design.py` | 1 min |
| `09_summary.py design` | < 1 min |
| `08_test.py` with `-e FAV_TOUCH_TEST=1` | 7 min; run once. It runs 05 / 06 / 09 in test mode itself. |

Requires the `research/favorites_v2` caches (`markets.parquet`, `tape_v1`, `tape_v2`) and its `trig_lib` / `fav_stats`.
