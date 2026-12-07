# updown_identify — asset and window of chain-only crypto "Up or Down" markets

The study found a creation-time rule: for markets from known accounts it gives asset and horizon at 100% on held-out data. The catch is that Polymarket replaced every creating account in August, so the rule needs a maintained registry. All 56 accounts seen so far are labelled, and the method that labels new ones is validated.

**Scope:** the crypto resolver's markets (oracle `0x58e1745bedda7312c4cddb72618923da1b90efde`), i.e. the 5m / 15m / 4h `<a>-updown-<h>-<epoch>` families. They carry no text on chain.

**Validation data:**
- **Truth:** 66,007 markets that have both a catalog slug and chain creation facts. This is the discovery backfill's overlap with the catalog (windows 2026-04-11 → 05-05). Catalog rows there do carry `created_block`.
- **Out-of-sample check:** chain-only data up to the head, 2026-09-28.
- **Split:** TRAIN = windows before 2026-04-22 (28,719 markets); TEST = 2026-04-22 → 05-05 (37,288), used once.

## Executive summary

1. **The account that creates a market tells you its series.**
   - Every (asset, horizon) series is prepared by one dedicated ERC-4337 smart account, which later also resolves it. That account is the `sender` of the EntryPoint (`0x4337084d…`) `UserOperationEvent` that follows the `ConditionPreparation` in the same transaction.
   - Catalog overlap: 21 accounts = 7 assets × 3 horizons, each 100% one series.
   - The resolution reporter is the creator in 100% of 2,964 checked resolutions.
2. **The window comes from the block timestamp.** Markets are prepared 86,064 s (23 h 54 min, TRAIN median) before their window opens. This is the same for 5m, 15m and 4h, with 99% within ±60 s.
   - `start = H·round((ts + 86,064)/H)`, `end = start + H`.
3. **Held-out accuracy at creation** (TEST, n = 37,288; the registry and the lead were learned on TRAIN only; the ported `identify.py` reproduces every number):

   | measure | result |
   |---|---|
   | asset + horizon | **100%** (37,288 / 37,288), Wilson 95% [99.990, 100] |
   | exact (asset, horizon, start, end) | **99.81%** [99.76, 99.85] |
   | markets flagged ambiguous | 0.30% (all misses are here) |
   | exact, unflagged markets | **100%** (37,176 / 37,176) |

   - Flagged markets are catch-up bursts after creation outages; their start is ambiguous between neighbouring slots.
   - The answer is available about **23.9 h before the window opens**, and needs **no Binance feed**.
4. **Flagged starts settle once trading starts.** `resolve_start` fits each candidate window's expected price path to the market's fills: about 0.5 before the window, fair value during it, settled 0/1 after it.
   - On the 135 flagged tape markets it is right for 87% [81, 92] after 60 s and 91% [85, 95] after 120 s. The flagged guess alone is 64%.
   - Overall, about 99.97% of windows are exact 2 minutes into the window.
5. **The accounts rotate, so the registry has to be maintained.** Census of every creator in the 00:00 / 12:00 UTC slots, 2026-05-04 → 09-27 (293 slots):
   - The 21 April accounts were the only creators until 08-05.
   - New generations appeared from 08-06, together with an **8th asset, ZEC**.
   - The April accounts stopped after 08-15 12:00.
   - Since 09-02 there are 24 accounts (8 assets × 3 horizons).
   - **The April registry alone identifies 0% of today's markets.**
6. **Outcome matching labels unknown accounts within hours.** It compares an account's resolved outcomes with the 1m Binance proxy of every candidate, weighting each window by the size of the move.
   - **Held-out** (every April account treated as unknown, 54 candidates, decision margin ln 1000):

     | horizon | correct | windows to decide (median) |
     |---|---|---|
     | 5m | **100% of 553 runs** [99.3, 100] | 22 (1.8 h) |
     | 15m | 100% of 183 decided runs | 20 (5 h) |
     | 4h | 13/13 | 24 (4 days) |

   - **On chain:**
     - All 21 April accounts are re-confirmed out of sample (May → Aug), with margins of 120–481 nats and 95–100% agreement.
     - 35 newer accounts are labelled, with margins of 94–710 nats.
     - Within each generation and horizon there is exactly one account per asset. That falls out of the data unforced, so it is an independent consistency check.
   - **Registry today: 56 accounts.**
7. **Slot elimination** (one unknown account in an otherwise known batch takes the missing series) is correct for 99.97–100% of simulated single-account rotations, at the first creation. It could not have handled August, where a whole generation rotated at once and ZEC was new.
8. **Price co-movement is too weak to identify one market fast.**
   - Best of 90 variants chosen on TRAIN: 41% right after 60 s, 74% at the end of a 5m window (7 candidates, chance 14%).
   - Joint assignment across a slot gets 84%; pooling 8 markets of one account gets 93%.
   - Nothing reaches 99% within a window, so `identify()` never guesses an asset from prices.
9. **Hourly and daily "Up or Down" markets are out of scope.** They come through the UMA adapter with question text on chain (e.g. "Bitcoin Up or Down - July 24, 4PM ET"; checked in the DB). There is still no hourly ZEC.
10. **No questionId preimage was found** (3,592 shapes tried, including slugs, questions, Gamma and token ids, asset × timestamps in several encodings, and Chainlink Data Streams feed ids, with keccak and sha256). The resolver's report event carries a different, unrelated 32-byte id. Neither is needed.

## 1. What the chain carries (03, 04, 08)

**Creation.**
- A bundler EOA calls `handleOps`. A smart account then runs `execute(CTF, 0, prepareCondition(oracle, questionId, 2))`.
- Logs in the transaction: BeforeExecution, ConditionPreparation, UserOperationEvent (topic2 = sender) and two Polygon fee transfers.
- What each field tells you (pilot day with full calldata: 2,716 preparations; all 66,024 in the overlap):

  | field | identifies the series? |
  |---|---|
  | **userOp sender** | **yes: one account per (asset, horizon)** |
  | block timestamp | **yes: the window start (lead ±60 s)** |
  | bundler EOA | no (25 EOAs; mean series purity 22%) |
  | bundle size / position | no: 1 op per tx until August; 1–8 mixed ops per bundle since September |
  | order within the slot | no (a series' modal rank holds 15% of the time; random = 14%) |
  | userOp nonce | no (fresh random 192-bit key, sequence always 0) |
  | gas, paymaster (`0x0000…0804ff44…8add`) | no (identical for all) |
  | questionId | no (random) |

- The UserOperationEvent pairing matched the calldata sender for 2,716 / 2,716 preparations, including 2- and 3-op bundles.
- A slot's markets (7 / 14 / 21, and 8 / 16 / 24 since ZEC) are prepared within one or two blocks.

**Resolution.**
- The same account calls the resolver, which emits `0xc50439cd…` (topic1 = reporter, data = report id + payouts), followed by the CTF ConditionResolution.
- Resolution delay after window end: median 22–36 s, p99 88 s, max 1,218 s.
- After the fact:
  - end = resolution time − delay is right for 99.87% (5m), 99.99% (15m) and 100% (4h);
  - the creation → resolution span gives the horizon for 99.8–100%.

## 2. Creation rule (05_creation_rule.py)

**Lead time** (start − block timestamp, TEST, seconds):

| horizon | p1 | p5 | p50 | p95 | p99 |
|---|---:|---:|---:|---:|---:|
| 5m | 85,938 | 86,002 | 86,054 | 86,070 | 86,072 |
| 15m | 85,940 | 86,004 | 86,054 | 86,070 | 86,072 |
| 4h | 86,002 | 86,034 | 86,060 | 86,070 | 86,074 |

**Off-schedule episodes.** There were 8 in April–May: one batch prepared about 200 s early, and 7 catch-ups 5–16 min late. Inside a catch-up burst the order is random (the late market comes first only about 40% of the time), so the start cannot be recovered at creation.

`SequenceTracker` flags three patterns per account:
- **burst:** creations less than 60 s apart;
- **clash:** a creation that rounds onto the previous start;
- **gap:** a creation that skips a slot.

TEST results by horizon:

| TEST | n | series | exact | flagged | exact, unflagged |
|---|---:|---|---|---:|---|
| 5m | 27,534 | 100% | 99.77% | 0.36% | 100% |
| 15m | 9,180 | 100% | 99.92% | 0.15% | 100% |
| 4h | 574 | 100% | 100% | 0 | 100% |

**Flagged-start tie-break** (16_burst_tiebreak.py, all 135 flagged markets with tape fills): 54% / 70% / 87% / 91% correct at 10 / 30 / 60 / 120 s into the market's window. Do not use it on unflagged markets: there it scores 83% at 120 s, against 100% for rounding.

## 3. Fallbacks for an unknown account

**Slot elimination** (14_validate_identify.py; every TEST market re-sent from a fresh account):

| horizon | applies to | correct when it applies |
|---|---:|---|
| 5m | 99.66% | 99.97% (7 errors in 27,440) |
| 15m | 99.59% | 100% |
| 4h | 100% | 100% |

**Outcome matching** (11_outcome_match.py).

How it works:
- **Proxy:** for each candidate, the 1m Binance open of the start minute vs the close of the last minute.
- **Agreement:** the true asset agrees with the outcome 94–98% (5m / 15m) and 97.6–100% (4h); the best wrong candidate agrees 66–89% (BTC ↔ ETH 82–84%).
- **Move weighting:** the chance that proxy and outcome disagree, by size of the move (TRAIN): <0.5 bp 0.40; 0.5–1 bp 0.19; 1–2 bp 0.10; 2–5 bp 0.012; >5 bp 0.002.

Sequential rule, margin ln 1000, TEST (runs start every 50th window):

| horizon | candidates | runs | decided | correct | windows (median / p90) | hours (median / p90) |
|---|---|---:|---:|---|---|---|
| 5m | 7 assets | 553 | 100% | 100% | 18 / 33 | 1.5 / 2.8 |
| 5m | 54 | 553 | 100% | 100% [99.3, 100] | 22 / 36 | 1.8 / 3.0 |
| 15m | 54 | 189 | 96.8% | 100% (183) | 20 / 32 | 5.0 / 8.0 |
| 4h | 54 | 14 | 93% | 13/13 | 24 / 29 | 96 / 116 |

- Without move weighting, 5m needs about 50 windows for 98.5%.
- `identify.learn_account` labels 7/7 accounts per horizon given 30 (5m, 4h) or 50 (15m) windows, and never mislabelled at fewer.
- The runs overlap in time, so the confidence intervals are optimistic.

**Price co-movement** (12_comovement.py). Best of 90 variants chosen on TRAIN: centered level at 4 s lag for 5m, 10-s differences at 4 s for 15m, level at 6 s for 4h. TEST, one market, 7 candidates:

| horizon | 30 s | 60 s | 120 s | 300 s | window end | joint slot, at end | 8 pooled markets |
|---|---:|---:|---:|---:|---:|---:|---:|
| 5m | 30% | 41% | 57% | — | 74% | 84% | 93% |
| 15m | 28% | 41% | 55% | 62% | 73% | 71% | 93% |
| 4h | — | 22% | — | 26% | 65% | 78% | 89% |

- With a margin rule, a single 5m market reaches 97% only at the window end, and then only for the 30% of markets that clear the margin.
- Through the identify.py code path: 52% accuracy at 60 s on the 14% of markets it decides.

## 4. After the catalog: the accounts rotate (07, 13)

**Census** (markets / accounts / April-registry accounts per census slot):

| period | slot counts |
|---|---|
| 05-04 → 08-05 | 21 / 21 / 21 in all slots |
| 08-07 → 08-13 | 48 / 48 / 21 |
| 08-14 → 08-15 | 56 / 56 / 21 |
| 08-16 → 09-01 | 32 / 32 / 0 |
| 09-02 → 09-27 | 24 / 24 / 0 |

**Labelling data:**
- three whole days of resolution reports (08-10, 08-25, 09-26; 14,944 resolutions);
- the blocks after every 4h boundary since 08-07;
- census markets that discovery had already resolved.
- Horizon comes from each account's resolution cadence. Asset comes from move-weighted outcome likelihoods over 7 assets + 47 spot pairs + 11 Binance USD-M TradFi perpetuals.

**Account generations found:**

| generation | active | accounts |
|---|---|---|
| April accounts | → 2026-08-15 | 21 (7 assets × 5m/15m/4h) |
| first ZEC set | 08-06 → 08-15 | 3 (5m, 15m, 4h) |
| 5m | 08-07 → 09-01 | 8 (one per asset, incl. ZEC) |
| 15m | 08-07 → now | 8 |
| 4h | 08-07 → now | 8 |
| 5m | 08-14 → now | 8 |

- Between 08-14 and 09-01 two parallel 5m series per asset ran.
- A September sanity check: the 8 preparations in block 94,567,882 map through the registry to BTC/ETH/SOL/XRP/DOGE/BNB/HYPE/ZEC 5m, window 09-29 00:50–00:55 UTC.

## 5. identify.py (deliverable) and its validation

`research/updown_identify/identify.py` is pure standard library (`math`).

Functions:
- `user_op_sender`
- `window_start`
- `SequenceTracker.add` → (start, ambiguous, re-flags)
- `eliminate`
- `horizon_from_cadence`
- `asset_from_outcomes` (move-weighted)
- `resolve_start`
- `learn_account`
- `identify(created_ts, sender, registry, start, batch, history, outcomes, proxy, candidates, fills, price, sigma, now)` → `Identification(asset, horizon, start, end, confidence, method)` or None.

`REGISTRY` holds all 56 accounts; it matches `results/registry_full.csv` exactly.

Methods, in order:

| method | confidence (held-out accuracy) |
|---|---|
| `registry` | 0.9999 |
| `slot_elimination` | 0.999 |
| `outcome_match` | 0.998 |
| any method, ambiguous start | 0.4 until `resolve_start` has seen trading, then 0.9 |

`asset_from_prices` is kept, but `identify()` does not use it.

Validated end to end on TEST by `14_validate_identify.py`, with the registry learned on TRAIN and starts from `SequenceTracker` in chain order:
- series 37,288 / 37,288;
- exact 37,218 / 37,288;
- unflagged 37,176 / 37,176 exact.

## 6. Limitations

- **The registry went stale once already.** It would have silently identified nothing after 2026-08-15. Production must alert on unknown creators.
- **Truth exists only for April.** The August and September labels come from outcome matching, a model, but they are internally consistent: one account per asset, with large margins.
- **4h accounts label slowly** from outcomes (6 windows per day, about 4 days).
- **Quiet days weaken the 1m proxy.** On 09-26 true-asset agreement fell to 76–89%, so labels need more windows there.
- **The census samples 2 slots a day** plus 3 resolution days. Production sees every creation.
- **Co-movement and the tie-break were measured on the V1 tape** (April, fills before the cutover).
- **HYPE** is a USD-M perpetual on Binance (no 1s spot data).
- **EntryPoint dependence.** The pairing assumes EntryPoint v0.7-style event order. If Polymarket moves to another EntryPoint, update `ENTRY_POINT`.

## 7. Production spec

**D1. Discovery (`ingest/discovery.py`).**
- Add `ENTRY_POINT = 0x4337084d9e255ff0702461cf8895ce9e3b5ff108` to `ADDRESSES` and `TOPIC_USER_OP = 0x49628fd1471006c1482da88028e9ce4dbb080b815c9b0344d39e5a8e6ec1419f` to `TOPICS`.
- Add `CRYPTO_ORACLE` with its report topic `0xc50439cd283e6353c0e168fc9138df7f9d5ef15bd02cc0e63cb80f5e474b2e27`.
- Cost: +60–100 logs (60–90 KB) per 100-block step, measured at 85.5M, 89.0M and 94.55M.
- For each crypto-resolver preparation: `creator = identify.user_op_sender(prep, tx_logs)`, plus `created_ts` = the log's `blockTimestamp`.
- For each resolution: `reporter` = the report event just before it in the transaction.
- Store `creator`, `reporter` and `created_ts`, e.g. in `raw_data`.
- Alert on a crypto-resolver preparation with no UserOperationEvent, or on reporter ≠ creator.

**D2. Registry table** `updown_account(sender PK, asset, horizon, source, margin_nats, windows, first_seen_block, last_seen_block, updated_at)`.
- Seed it from `results/registry_full.csv` (21 slug-truth + 35 chain-labelled accounts).

**D3. `updown_window(condition_id PK, asset, horizon, start, end, method, confidence, ambiguous, creator)`**, written in the discovery step transaction:
- `SequenceTracker` state = the creator's last row (index on creator).
- `batch` = the step's other crypto-resolver preparations within 30 s.
- Unknown creator: horizon from cadence once there are ≥ 3 creations; asset stays NULL until D4 labels it.
- The FV service calls `resolve_start` for ambiguous rows from 60 s into the earliest candidate window.

**D4. Account-learning cron job** (hourly; house cron, no Celery).
- For each creator not in the registry: `identify.learn_account(creation timestamps, resolved windows [(start, end, winning_index = 0)], candidates, proxy)`.
- Insert the label when the margin ≥ ln 1000, then back-fill its `updown_window` rows. Its markets already exist about 24 h ahead, so future ones are identified at creation.
- `proxy` = Binance 1m klines of the listed assets plus the ~50 largest USDT spot pairs. Sources:
  - `api.binance.com/api/v3/klines` needs an egress-allowlist entry;
  - data.binance.vision daily zips arrive the next day, so labels would lag up to a day.
- Expected time to label a new account: 5m about 26 h after its first creation (24 h lead + ~2 h of resolutions); 15m about 29 h; 4h about 5 days.
- Alerts: new creator seen; a registered creator misses ≥ 3 of its slots; label added.

**D5. Daily monitors.**
- Share of preparations with a registered creator (alert < 100%).
- Median lead (alert if it drifts > 30 s from 86,064).
- Reporter = creator share.
- Per-account agreement with its asset's proxy (alert < 85% on a day with median |move| > 3 bp).

**Binance data needed.**
- Registry path: **none**.
- Learning job: 1m klines of the candidate universe.
- FV service (crypto_updown P3): 1s feeds for the **8** assets — BTC, ETH, SOL, XRP, DOGE, BNB (spot), HYPE (USD-M HYPEUSDT) and **ZEC (ZECUSDT, new)**.

**Hourly / daily markets:** parse `question` with the `Q_TIME` / `Q_DATE` rules of `research/crypto_updown/01_markets.py`.

## Files

All under `/home/aula/apps/polyscanner/research/updown_identify/`.

**Scripts:**
- `01_truth.sh` — DB exports
- `02_targets.py`
- `03_fetch_creation.py`
- `04_creation_features.py`
- `05_creation_rule.py`
- `06_fetch_anchors.py`
- `07_targets_chain.py`
- `08_fetch_resolution.py`
- `09_binance.py`
- `10_fills.py`
- `11_outcome_match.py`
- `12_comovement.py`
- `13_census.py`
- `14_validate_identify.py`
- `15_time_to_identify.py`
- `16_burst_tiebreak.py`
- helpers: `rpc_common.py`, `decode_common.py`, `identify_common.py`
- `identify.py`
- `run_all.sh` — end-to-end runner

**`results/*.csv` (~250 KB):**
- creation rule: `creation_accuracy`, `creation_confusion`, `creation_lead`, `creation_registry`, `creation_batching`, `creation_start_errors`
- after the fact: `resolution_rule`, `burst_tiebreak`
- outcome matching: `outcome_agreement`, `outcome_accuracy`, `outcome_declare`, `outcome_eps`
- co-movement: `comove_train_scan`, `comove_accuracy`, `comove_account`, `comove_margin`, `comove_confusion`
- census: `census_daily`, `census_accounts`, `census_labels`, `census_pooled`, `registry_full`
- identify.py validation: `identify_registry`, `identify_elimination`, `identify_fallback`, `identify_comove`
- summary: `time_to_identify`, `truth_coverage`

**Cache:** 0.63 GB. About 10k RPC requests were made at ≤ 2 requests/s.

No production code was changed.
