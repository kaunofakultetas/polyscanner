# Signals — does skilled / informed wallet flow predict outcomes beyond the price?

_Study `research/signals`. Data: the V1 tape, 2022-11-21 → 2026-04-28, with resolutions from the market snapshot, which stop ≈ 2026-04-16. Scripts `01…09_*.py` produce every number; tables are in `results/*.csv` and fitted models in `results/models/`._

## Executive summary

- **Skill persists, but weakly.** The score is a point-in-time, empirical-Bayes-shrunk ROI: Σ min(pnl, vol) / (Σ vol + $100k), over ≥10 resolved markets whose outcome was known before the week. In all 27 variants × 3 training-period split dates, past score rank-correlates positively with future ROI (Spearman 0.05–0.19). In the 2025-01 split, the top-5% tier's future ROI was 0.84% vs 0.41% for all eligible wallets and −0.49% for the bottom 5% ($1.25B of top-5% future volume).
- **Flow adds information beyond the price — a little.** Daily-scan population, test Jan–Apr 2026 (967k rows, 163k markets):
  - Log-loss: 0.3214 (recalibrated price) → 0.3139 (price + the market's own tape, LightGBM; −2.4%) → **0.3115 with wallet flow**.
  - Total vs baseline: −3.1%, Δ −0.0099 [−0.0112, −0.0088]. AUC 0.906 → 0.909; Brier Δ −0.0021 [−0.0023, −0.0018].
  - **Flow beyond price + tape: Δ −0.0024 [−0.0029, −0.0019] (−0.75%) on test, −0.0011 [−0.0019, −0.0001] on valid.**
  - Last-trade-anchored points (T−1/6/24h, descriptive): −4.9% total, flow −1.0% [−1.1, −0.9].
- **One feature at a time, the sign is stable but the effect is small.** Holding the recalibrated price fixed, 1 SD of skilled 24h net-flow imbalance shifts log-odds by +0.022 / +0.036 / +0.068 (train / valid / test; z 1.8 / 4.1 / 8.1) on daily scans, and +0.11 / +0.06 / +0.16 at T-anchors. More bottom-tier wallets long predicts the opposite (T-anchors: −0.09 / −0.04 / −0.08). Whale and new-wallet flow show no consistent effect. The gain is mostly sports (−0.0055 [−0.0066, −0.0043]).
- **The gain lives in stale markets.** Flow increment by age of the last maker fill (test):

  | age of last fill | share of rows | flow increment |
  |---|---|---|
  | ≤ 5 min | 7% | **+0.0005 [+0.0001, +0.0009]** (worse) |
  | 5 min–1 h | 18% | +0.0002 |
  | 1–24 h | 48% | −0.0008 |
  | > 24 h | 28% | **−0.0074 [−0.0088, −0.0060]** |

  Validation shows the same pattern. Where a market is actively trading, its price already contains the skilled flow.
- **No tradable edge after costs.** Setup: last fill ≤ 5 min old, trigger on the pre-t price only, execution at the realized next-hour side VWAP, 1% fee, fractional Kelly. Every model and flow strategy loses on test:
  - gb_flow at θ = 2 pp: ROI −17% [−25, −7] (1,899 bets). At the validation-chosen θ = 15 pp: −88% on 14 bets.
  - Skilled-flow rule (24h net ≥ $10k): −11.5% [−15.5, −7.4], per-share edge −0.7c [−2.1, +0.4].
  - Random entry: −21% to −26%.
  - crypto_updown best: +5.0% [−3, +13] (not significant).
- **Information half-life ≈ 5 minutes.** Skilled wallets' taker fills beat their own execution price by +0.34 pp/share [0.24, 0.44]; random taker fills lose −0.46 pp. A follower keeps +0.22 pp after 1 min and ≈ +0.17 pp from 5 min to 1 h [0.08, 0.27]. Half-life ≈ 4.6 min (sports ~9 s, crypto up/down ~10 s). The residual is ~1/5 of spread + fees.
- **Robustness.** Removing market-maker-like wallets, removing hyperactive wallets, or keeping only the top 1% *weakens* the increment. Skill-labeled flow carries 63–75% of it; skill-free flow alone hurts. Walk-forward: no gain in H1 2025, significant every month from Nov 2025.
- **Recommendation.** Productionize the skill score and a per-market smart-money flow panel as analytics. Expose the model as a fair-value estimate for quiet markets (with a freshness flag), **not** as a trading signal.

## 1. Question and design

Can the flow of wallets with a good track record ("skilled"), plus other informed-flow proxies, predict how a market resolves beyond what its price already says? The proxies are whales, brand-new wallets and aggressive taker order flow. And can a model trade it after costs?

Everything is point-in-time:

- **Skill** of a wallet at time t uses only outcomes known before t (§3).
- **Features** at decision time t use only fills strictly before t (§4).
- **Splits** are strict in time and by market (§5). No modelling choice was made on the test period.

## 2. Data and universe

- **Tape:** `trades_v`. Wallet-level quantities use **all** of a wallet's rows (its own fills). Market price and volume use **maker rows only**.
- **Outcome:** `markets_v.win1` (exact [1,0] / [0,1] payouts). Snapshot resolutions stop around 2026-04-16. Markets whose trading ended later are unresolved and absent, so the test period is effectively 2026-01-01 → mid-April and slightly enriched in short-lived markets near its end.
- **Universe:**
  - 506,805 resolved markets with fills outside crypto_updown ("main").
  - 218,877 crypto_updown markets, of which a 1-in-8 hash sample by market id is used (family U; up/down is ⅔ of the 2026 tape and is analysed strictly separately).
  - One heavy pass (`02_fills.py`) extracts 490M fills (maker + taker rows).
- **Time profile (main):** 40k markets resolve before 2025-07-01, 115k in H2 2025 and 351k in Jan–Apr 2026. Up/down barely exists before mid-2025 (2k markets).

## 3. Point-in-time skill score (`03_skill.py`)

    skill(w, week k) = Σ_m min(pnl_m, 1·vol_m) / (Σ_m vol_m + $100,000)

The sum runs over the markets m of the domain that wallet w traded and whose outcome was known before week k started.

- **Inputs:** pnl_m is the exact token1-equivalent PnL (Σcash + win1·Σtok1); vol_m is the wallet's USD volume in m. The per-market gain cap (≤ 1× volume) stops one lottery ticket from making a wallet skilled. V0 = $100k is a pseudo-volume prior that shrinks thin records toward 0.
- **Known time:** the tape has no resolution timestamp. An outcome counts as known at the market's last fill if that last maker price was decisive (≤ 0.05 or ≥ 0.95); otherwise at the later of the last fill and the scheduled end. This delays 1.8% of main markets, median 0.24 days.
- **Domains:** "main" (outside crypto_updown) and "ud" (crypto_updown) are scored separately and label only their own domain's fills.
- **Eligibility and labelling:** ≥ 10 resolved markets in the domain. Weekly snapshots; every fill is labelled with the snapshot of its own week, never later information.
- **Parameter choice** (training period only, `results/skill_persistence.csv`):
  - 27 variants: V0 ∈ {1k, 10k, 100k} × cap ∈ {1, 3, none} × N_MIN ∈ {5, 10, 25}.
  - 3 split dates (2024-01-01, 2024-07-01, 2025-01-01), each with the next 6 months of newly opened positions as the future.
  - Stated criterion: the variant whose top-5% tier captures the most excess future PnL (Σ over splits of (top-5% ROI − eligible ROI) × top-5% future volume) among N_MIN ≥ 10.
  - Winner: V0 = 100k, cap 1 ($9.5M excess; V0 = 10k gave $5.4–6.0M, V0 = 1k $2.3M).
- **Snapshot tables:** main 19.8M wallet-weeks (804k eligible wallets); ud 1.5M (211k).
- **Tiers:** absolute cuts at training wallet-week quantiles (`results/skill_thresholds.csv`, `results/models/feature_spec.json`):

| tier | main | ud | meaning |
|---|---|---|---|
| `top` (headline) | skill ≥ 0.001257 (q95) | ≥ 0.00674 | top 5% of eligible wallet-weeks — broad: skilled wallets appear in ~90% of markets |
| `top1` | ≥ 0.017704 (q99) | ≥ 0.035332 | top 1% |
| `top10` | ≥ 0.000302 (q90) | ≥ 0.002159 | top 10% |
| `topnomm` | `top` minus market-maker-like (maker share ≥ 0.6 and two-sided share ≥ 0.5) | same | |
| `topnoact` | `top` with < 1,390 resolved-market trades (q99) | < 18,694 | hyperactive removed |
| `bot` | ≤ −0.003972 (q05) | ≤ −0.019475 | bottom 5% |

## 4. Decision points and features (`04_features.py`)

**Decision families** (t = decision time):

- **R — daily scans (headline, tradable).** One scan per calendar day at a random second (seeded; the same second for all markets that day). Every market with a fill before t and a fill after t is included — the real-time population of a daily scanner. 3.06M rows; 2.44M after purging markets that straddle split boundaries.
- **T — t = t_last − {1h, 6h, 24h}** (the brief's anchors). Descriptive only: t_last is future information, so market age and time-to-end are not used with T (they would reveal early resolution). Markets whose last fill is within 3 days of the cutover are skipped. 0.92M rows.
- **U — crypto_updown:** t = end − {0.5, 0.2} × window. 51k rows.

**Features** (fills strictly before t; flows are Σ long1·usd, positive = net long token1; exact definitions in the production spec):

| group | features |
|---|---|
| price | p = maker VWAP of [t−1h, t) (U: [t−5m, t)), else last maker fill; logit momentum vs t−1h / 6h / 24h; staleness; spread proxy (ask-side − bid-side VWAP of the last hour) |
| activity | maker USD volume 5m / 1h / 24h / open; fill count; age and time to scheduled end (R, U); neg_risk; category (U: horizon) |
| skilled flow | per set: net flow 1h / 24h / open (all rows of its wallets) and taker-only net flow of `top`; imbalance = flow / all-row volume; share of volume; **# wallets currently long / short** and **net token1 position** — exact, from running per-(wallet, market) positions with a delta per fill, so tier changes between fills are handled |
| other proxies | bottom-tier flow / counts / position; skill-weighted flow Σ clip(skill, ±0.5)·long1·usd; whale taker flow (orders ≥ $5k) and count; new-wallet flow (first tape fill < 7 days before) on all rows and taker rows; total taker order-flow imbalance |
| backtest only | ask-side / bid-side VWAP and USD of [t, t+1h) |

**Implementation:** DuckDB labels the fills; vectorized numpy then builds per-market prefix sums and probes them by searchsorted. The numpy output was checked against an SQL implementation on one bucket: all 106 columns match.

The check exposed a DuckDB gotcha: `greatest` / `least` skip NULLs, so `least(greatest(NULL, −0.5), 0.5)` returns −0.5, not NULL. The SQL version had silently treated every non-eligible wallet as skill −0.5.

## 5. Models and protocol (`05_models.py`)

The same rows get a ladder of models:

| model | inputs |
|---|---|
| `price` | raw p |
| `recal` | y ~ a + b·logit(p) — **baseline** |
| `lr_meta` | recal + category / anchor intercepts and slopes + the market's own tape metadata |
| `lr_flow` | lr_meta + flow |
| `gb_meta` | LightGBM on the lr_meta inputs, boosting **from** the recal logit (init_score) |
| `gb_flow` | gb_meta + flow |

`gb_flow − gb_meta` isolates what the flow adds beyond everything price and tape say.

**Protocol:** fit on train; choose C (3 values) and LightGBM settings (4 configs, early stopping on validation log-loss) on valid; refit on train+valid with the chosen rounds; score test.

**Splits** (t = decision time, T = the market's last fill):

| split | main (R, T) | crypto_updown (U) |
|---|---|---|
| train | T < 2025-07-01 | T < 2025-11-01 |
| valid | t ≥ 2025-07-01, T < 2026-01-01 | t ≥ 2025-11-01, T < 2026-01-01 |
| test | t ≥ 2026-01-01 | t ≥ 2026-01-01 |

Rows of markets straddling a boundary are purged. Split sizes (train / valid / test rows):

| family | train | valid | test |
|---|---|---|---|
| R | 734,711 | 735,860 | 967,398 |
| T | 108,604 | 242,797 | 564,263 |
| U | 4,037 | 7,841 | 39,187 |

**Uncertainty:** paired Poisson bootstrap over events (neg-risk siblings share one cluster).

**Validation-chosen settings:**
- R: num_leaves 63, min_data 300, only 19–23 boosting rounds (little to learn), LR C = 0.003.
- T: 15 leaves, ~300 rounds.
- U: rerun once after its price was moved to the 5-min VWAP, because the first *training* fit showed a recal slope of 2.5 (the prior hour of a 5–15 minute window is mostly pre-window prints).

## 6. Results

### 6.1 Forecast quality (test, `results/metrics_*.csv`)

| family | recal LL | gb_meta LL (Δ) | gb_flow LL (Δ vs recal, CI) | flow beyond meta (CI) | AUC recal → gb_flow |
|---|---|---|---|---|---|
| R daily scans | 0.3214 | 0.3139 (−2.4%) | 0.3115 (−3.1%, [−0.0112, −0.0088]) | −0.0024 [−0.0029, −0.0019] | 0.906 → 0.909 |
| T t_last−h | 0.2814 | 0.2704 (−3.9%) | 0.2677 (−4.9%, [−0.0144, −0.0131]) | −0.0027 [−0.0030, −0.0024] | 0.941 → 0.945 |
| U up/down | 0.4787 | 0.4705 (−1.7%) | 0.4683 (−2.2%, [−0.0116, −0.0093]) | −0.0023 (valid: **+0.0036**, worse) | 0.854 → 0.860 |

- **Validation increments:** R −0.0011 [−0.0019, −0.0001]; T −0.0017 [−0.0021, −0.0013].
- **Calibration (R test):** recal slope 0.89, ECE 0.017; gb_flow slope 0.95, ECE 0.011.
- **T by anchor** (gb_flow vs recal): T−1h −10.7%, T−6h −2.5%, T−24h −2.9%.
- **Per category** (R test, flow beyond meta, `results/robustness.csv`): sports −0.0055 [−0.0066, −0.0043]; economics −0.0028 [−0.0068, −0.0000]; politics −0.0016 [−0.0034, +0.0001]; crypto_other, culture, other and weather are 0 within CI.
- **By price bin:** the gains concentrate at p ≥ 0.85, where the price is miscalibrated. In daily scans, markets priced 0.85–0.95 resolve YES only 79% of the time.

### 6.2 Conditioning on price, model-free (`flow_by_price.csv`, `flow_effects.csv`)

Within price bins (R test), markets with **no** skilled 24h flow carry most of the high-price overpricing: y − p = −0.14 at p ∈ [0.85, 0.95), −0.08 on valid. These are stale last prints. Where flow exists, skilled net selling predicts lower outcomes than net buying in every mid/high bin (by +1 to +9 pp, same sign on valid).

One-feature offset logits (β per SD, event-clustered):

| feature | R train / valid / test | T train / valid / test |
|---|---|---|
| skilled 24h imbalance | +0.022 / +0.036 / +0.068 (z 1.8 / 4.1 / 8.1) | +0.110 / +0.060 / +0.157 (z 5.9 / 5.4 / 20.1) |
| skilled 1h flow | +0.007 / +0.013 / +0.020 | +0.098 / +0.071 / +0.090 |
| bottom-tier long − short | −0.039 / −0.021 / +0.007 | −0.086 / −0.044 / −0.076 |
| whale 24h | +0.006 / +0.009 / +0.004 (ns) | +0.034 / −0.013 / −0.003 |
| new-wallet 24h | +0.012 / +0.004 / +0.002 (ns) | −0.031 / −0.017 / −0.010 |

U (test): 5-min skilled flow +0.23 (z 13), 5-min taker imbalance +0.30 (z 16), bottom-tier long − short −0.39 (z −15). Validation has the same signs but weaker, and the flow model did not beat gb_meta on U validation.

### 6.3 Where the gain lives (`freshness.csv`, `by_month.csv`)

**R**, by age of the last maker fill (test / valid):

| age | flow increment | price-shape + tape increment |
|---|---|---|
| ≤ 5 min | +0.0005 [+0.0001, +0.0009] / +0.0007 | −0.0014 |
| 5 min–1 h | +0.0002 / −0.0001 | −0.0017 |
| 1–24 h | −0.0008 / −0.0005 | −0.0042 |
| > 24 h | −0.0074 [−0.0088, −0.0060] / −0.0024 | −0.0188 |

**T** is the same: fresh (≤ 5 min) −0.0002 (ns) on test and **+0.0019** on valid. **By month (R):** the flow increment is −0.0011…−0.0030 every month, significant from 2025-11.

### 6.4 Trading backtest (test, `backtest_*.csv`; equity in `backtest_equity.csv`)

**Rules:**
- **Trigger:** only on information before t — the model re-anchored on the last print (its adjustment over its own price baseline applied to recal(p_last)) vs the last fill ± 1c.
- **Execution:** the realized side VWAP of [t, t+1h), fee on top, one bet per market held to resolution.
- **Sizing:** ¼-Kelly on a flat $100k bankroll, capped at 2% per bet and 10% of the side's next-hour USD.
- **Tradable rows:** only those whose last fill is ≤ 5 min old.
- **Selection:** thresholds chosen on valid by PnL at 1% fee.

R test, fee 1%:

| strategy | bets | ROI [CI] | per-share edge | max DD |
|---|---|---|---|---|
| gb_flow, θ = 15 pp (validation choice, from 10 validation bets) | 14 | −88% [−100, −37] | −1.9c | ≈ loss |
| gb_flow, θ = 2 pp | 1,899 | −17% [−25, −7] | +0.7c | ≈ loss |
| lr_flow, θ = 15 pp | 305 | −37% [−54, −20] | −1.7c | |
| recal, θ = 2 pp | 7,851 | −13% [−18, −8] | −0.9c [−2.0, +0.3] | |
| follow skilled 24h net ≥ $10k | 3,722 | −11.5% [−15.5, −7.4] | −0.7c [−2.1, +0.4] | $94k |
| follow top-1% 24h net ≥ $10k | 2,280 | −18.9% | | |
| ≥ 10 more skilled wallets long than short | 4,290 | −22% | | |
| random: always token1 / always token2 | 20k / 18k | −25.6% / −21.0% | −1.3c / −0.5c | |

- **Fee sensitivity (0 / 1 / 2 / 3%):** monotone worse. The skilled-flow rule goes −9.2% / −11.5% / −13.1% / −14.4%; at fee 0 its per-share edge is +0.01c.
- **Why dollar ROI is so negative at flat stakes:** it is dominated by cheap contracts, which are overpriced (favorite–longshot bias). The per-share edge weights bets equally.
- **Capacity:** the flow rule's bets had $41M of side volume in their next hour (≈ $4M deployable at 10% participation over 3.5 months), which is moot given the losses.
- **crypto_updown** (fill at the last print ± 1c, capacity = last-5-min volume):
  - lr_flow: +5.0% [−3.0, +13.2] (698 bets). gb_flow: −2.0% [−8.9, +4.1]. recal: −1.1% [−2.7, +0.4].
  - Flow rules: −2.1% to −3.5%. Random: −7%.
  - Nothing is significant.

**Post-hoc corrections (all after seeing test runs; all methodological, nothing tuned on test):**
1. The first runs (`backtest_*_naive.csv`) compared q with the *next hour's* price. That is future information, and it selected markets whose price then collapsed: −60% to −80% on valid and test alike.
2. Added the freshness filter.
3. Re-anchored the models on the last print. The brief's prior-hour VWAP lags fast markets, so un-anchored "edges" were bets on reversion to the hour average.

### 6.5 Information decay (`decay.csv`)

Event study on a 10% hash sample of skilled / bottom-tier taker fills and a disjoint 1% control of all taker fills. Remaining edge = long1·(y − p at +h), in pp per share, before costs.

| group (main markets) | own edge (at own fill price) | +1m | +5m | +1h | +24h | half-life |
|---|---|---|---|---|---|---|
| top (2.1M fills) | +0.34 [0.24, 0.44] | +0.22 | +0.17 | +0.17 [0.08, 0.27] | +0.11 | ≈ 4.6 min |
| control (1.0M) | −0.46 [−0.59, −0.34] | −0.24 | −0.17 | −0.08 | +0.01 | — |
| bottom (2.2M) | −0.45 [−0.62, −0.26] | −0.19 | −0.15 | −0.09 | 0.00 | — |

- **Price impact:** price moves +1.1 pp in the skilled trade's direction within 1 min and stays there.
- **By category:** sports own +0.23, fully absorbed within ~9 s. crypto_other / culture / weather: own ~+0.5 with ~+0.3 left at 1h.
- **By size:** $1k–10k trades carry +0.51 with a half-life ~15 min; USD-weighted, +0.93 [0.33, 1.60].
- **By period:** test half-life 208 s; valid 41 s.
- **crypto_updown top:** +0.95 [0.73, 1.19], half-life ≈ 10 s.
- **Implication:** a production "follow" signal would need seconds of latency, and the residual (~0.2 pp) is below one tick of spread.

### 6.6 Robustness (`robustness.csv`; 6 refit variants + 3 walk-forward periods per family, frozen settings)

Flow increment vs gb_meta (test / valid):

| variant | R | T |
|---|---|---|
| headline (`top` set) | −0.0024 / −0.0011 | −0.0027 / −0.0017 |
| top1 | −0.0002 / +0.0002 | −0.0018 |
| top10 | −0.0014 | −0.0029 |
| no market-maker-like | −0.0005 | −0.0025 |
| no hyperactive | −0.0006 | −0.0018 |
| skill-labeled flow only | −0.0015 | −0.0020 |
| skill-free flow only | **+0.0009** (worse) | −0.0013 |
| walk-forward 2025H1 / 2025H2 / 2026 | +0.0011 / −0.0007 / −0.0019 | +0.0008 / −0.0015 / −0.0027 |

The set variants lack the 3 taker-flow columns (computed for `top` only), a small handicap against the headline.

## 7. Limitations

- **Resolution timing:** the tape has no resolution timestamps, so the known-time rule is a proxy (production has `resolved_at`).
- **Snapshot cutoff:** resolutions stop ≈ 2026-04-16, and unresolved long-dated markets are missing (survivorship toward short-lived markets).
- **Thin training data:** the training period is small and early (40k markets), which is why R's LightGBM stops after ~20 rounds. The T anchors are not tradable.
- **Execution proxies:** the backtest uses trade prices, not the order book (next-hour VWAP as execution; post-window volume only for capacity).
- **Wallet PnL** ignores off-tape transfers and neg-risk conversions.
- **Broad skilled set:** the headline tier is broad. Stricter tiers carry less, not more, information.
- **crypto_updown** is a 1-in-8 sample with a shifted train/valid split.

## 8. Production spec

**What to build:**
- Build: (1) the weekly `wallet_skill` snapshot; (2) a per-market flow panel; (3) `fair_prob` from `gb_flow_R` as a fair-value estimate for quiet markets.
- Don't build automated "bet when fair_prob − price > θ" or "follow skilled flow" trading. Nothing was profitable after costs out of sample.

### 8.1 Row normalization (every `trades` row)

```sql
p1    := CASE WHEN nonusdc_side = 'token1' THEN price ELSE 1 - price END
long1 := CASE WHEN (direction = 'BUY') = (nonusdc_side = 'token1') THEN 1 ELSE -1 END
tok1  := long1 * token_amount
cash  := CASE WHEN nonusdc_side = 'token1'
              THEN CASE WHEN direction = 'BUY' THEN -usd_amount ELSE usd_amount END
              ELSE CASE WHEN direction = 'BUY' THEN token_amount - usd_amount ELSE usd_amount - token_amount END END
maker := role = 'maker'
dom   := 1 if the market is crypto_updown (raw_data->>'slug' LIKE '%-updown-%' OR question ILIKE '%up or down%') else 0
```

### 8.2 `wallet_skill` (weekly, Monday 00:00 UTC = the ISO week start)

Schema: `(week date, address text, dom smallint, n int, vol float, pnl float, skill float, maker_share float, two_share float, n_trades int, PK (week, dom, address))`.

```sql
WITH res AS (
  SELECT m.condition_id,
         CASE WHEN r.payout_numerators = '[1, 0]'::jsonb THEN 1.0 ELSE 0.0 END AS win1, <dom(m)> AS dom
  FROM polyscanner_marketresolution r JOIN polyscanner_market m ON m.id = r.market_id
  WHERE r.resolved_at < :week_start AND r.payout_numerators IN ('[1, 0]'::jsonb, '[0, 1]'::jsonb)
), wm AS (
  SELECT t.address, t.condition_id, res.dom,
         sum(cash) + min(res.win1) * sum(tok1) AS pnl,
         sum(usd_amount) AS vol,
         coalesce(sum(usd_amount) FILTER (WHERE role = 'maker'), 0) AS usd_maker,
         least(coalesce(sum(usd_amount) FILTER (WHERE long1 = 1), 0),
               coalesce(sum(usd_amount) FILTER (WHERE long1 = -1), 0)) AS usd_two,
         count(*) AS n_trades
  FROM trades_norm t JOIN res USING (condition_id) GROUP BY 1, 2, 3)
INSERT INTO wallet_skill
SELECT :week_start, address, dom, count(*), sum(vol), sum(pnl),
       sum(least(pnl, vol)) / (sum(vol) + 100000),                 -- CAP = 1, V0 = $100k
       sum(usd_maker) / sum(vol), 2 * sum(usd_two) / sum(vol), sum(n_trades)
FROM wm WHERE vol > 0 GROUP BY address, dom HAVING count(*) >= 10;  -- N_MIN = 10
```

- Maintain it incrementally: add rows to `wallet_market_resolved` on each resolution; the snapshot is then a GROUP BY.
- Production must use the real `resolved_at`. The research proxy (last fill if decisive, else max(last fill, end date)) exists only because the tape lacks it.

### 8.3 Tier cuts (frozen, `feature_spec.json`)

| tier | main | ud |
|---|---|---|
| top | skill ≥ 0.001257 | ≥ 0.00674 |
| top1 | skill ≥ 0.017704 | ≥ 0.035332 |
| bot | skill ≤ −0.003972 | ≤ −0.019475 |

- Market-maker-like: maker_share ≥ 0.6 and two_share ≥ 0.5.
- Hyperactive: n_trades ≥ 1,390 (main) / 18,694 (ud).
- Re-derive the cuts yearly from the trailing year's wallet-weeks.

### 8.4 Fill labels (on ingest)

A `trades` row at time s in market m gets the `wallet_skill` row (week = date_trunc('week', s), address, dom(m)); no row = not eligible. Then:

- `in_top` / `in_bot` from §8.3.
- `new = s − first_seen(address) < 7 days`, where first_seen = the wallet's first `trades` row.
- `whale = role = 'taker' AND usd_amount ≥ 5000`.

### 8.5 Per-market running state (streaming, per fill; or a 1-minute continuous aggregate of per-fill deltas)

Keep a cumulative per (condition_id, minute) — for the headline model second resolution is not needed. Columns:

- **Price series:** n_mk, tok_mk, pt_mk = Σ p1·tok and usd_mk over maker rows; the same split into ask (maker long1 = −1, i.e. the taker bought token1) and bid (maker long1 = +1).
- **All rows:** usd_all.
- **Taker rows:** ofi = Σ long1·usd; whale = Σ long1·usd over whale rows, plus n_whale.
- **New wallets:** newf = Σ long1·usd over new rows; newt = the same, taker only.
- **Skill-weighted:** swf = Σ clip(skill, −0.5, 0.5)·long1·usd over eligible rows.
- **Skilled taker flow:** tf_top = Σ long1·usd over taker rows with in_top.
- **Per set j ∈ {top, bot}:**
  - fl_j = Σ long1·usd and vo_j = Σ usd over in_j rows.
  - n_long_j / n_short_j / pos_j via a per-(address, market) running position pos = Σ tok1 (|pos| ≤ 1 token = flat). State = in_j·sign(pos), re-evaluated at each of the wallet's fills; the delta vs its previous state is added to the counts and to pos_j (in_j·pos).
- **Windows:** window w at time t = C(t) − C(t − w), using the last complete bucket strictly before each bound.

### 8.6 Model features (`spec_R.json`, 44 features, LightGBM categorical `cat`)

- **Price and tape:**
  - lp = logit(clip(p, .005, .995)), where p = maker VWAP of [t−1h, t), else the last maker fill.
  - vol_1h / 24h / open and nfill_open = log1p(...).
  - stale = log1p(seconds since last fill / 60).
  - spread = clip(ask1h − bid1h, ±0.5), with spread_na.
  - mom_1h / 6h / 24h = clip(logit(p_last) − logit(p at t−h), ±6), 0 when missing.
  - neg_risk; age = log1p(hours since first fill); tte = slog(end − t, 3600).
  - cat = category code in the order sports, politics, crypto_other, economics, weather, culture, other.
- **Flow:**
  - slog(x) = sign(x)·log1p(|x| / 100) for fl_top_1h / 24h / open, tf_top_1h / 24h / open, fl_bot_24h / open, pos_top, pos_bot, swf_1h / 24h / open, whale_24h / open, newf_24h / open, newt_24h, ofi_1h / 24h / open.
  - imb_top_24h = fl_top_24h / (usd_all_24h + 100); imb_top_open likewise.
  - share_top = vo_top_open / (usd_all_open + 100).
  - cnt_top = n_long − n_short; nl_top / ns_top = log1p(counts); cnt_bot likewise.
  - n_whale_open = log1p(count).

### 8.7 Model

```
fair_prob = sigmoid(-0.1733 + 0.95842·lp + booster.predict(x, raw_score=True))   # lgb_gb_flow_R.txt, 19 rounds
price-only baseline = sigmoid(-0.1733 + 0.95842·lp)
```

- Other families: T uses a = −0.0942, b = 1.01357 (`lgb_gb_flow_T.txt`); U uses a = 0.0052, b = 1.34666 on the 5-minute VWAP (`lgb_gb_flow_U.txt`).
- The linear alternatives (standardized coefficients plus means / SDs) are in `spec_*.json`.
- Retrain monthly on all resolved markets with the frozen settings. Track test log-loss vs the price-only baseline per staleness bucket and alarm if the gain turns positive.

### 8.8 Cadence

- `wallet_skill`: weekly (daily is fine too).
- Flow state: on ingest.
- `fair_prob`: every 5 minutes for open markets that changed.
- Any "skilled wallet just traded" alert: event-driven within seconds (half-life ≈ 5 min; seconds in sports and crypto up/down). It is informational only.

### 8.9 API — `GET /api/markets/<condition_id>/signals`

```json
{
  "price": {"last": p_last, "last_time": ..., "vwap_1h": p, "stale_s": ..., "fresh": true},
  "fair_prob": q, "price_only_prob": recal_p, "diff_vs_last": q - p_last,
  "confidence": {"stale_bucket": "<=5m | 5m-1h | 1h-24h | >24h",
                 "expected_logloss_gain": "from freshness.csv for this bucket",
                 "note": "a model/price gap on a stale market means the price is stale, not a tradable edge"},
  "skilled_flow": {"net_1h": ..., "net_24h": ..., "net_open": ..., "taker_net_24h": ..., "imbalance_24h": ...,
                   "n_long": ..., "n_short": ..., "net_position_tokens": ..., "share_of_volume": ...},
  "bottom_tier": {"net_24h": ..., "n_long": ..., "n_short": ..., "net_position_tokens": ...},
  "whales_24h": ..., "new_wallets_24h": ..., "taker_imbalance_24h": ...,
  "top_wallets": [{"address": ..., "skill": ..., "n_resolved": ..., "position_tokens": ...,
                   "net_flow_24h": ..., "last_trade": ...}],
  "model_version": "signals-2026-09", "updated_at": ...,
  "disclaimer": "not a validated trading signal"
}
```

`top_wallets` lists up to 10, ranked by |position|·skill.

## 9. Reproduce / regenerate

Run the stages in order from `/home/aula/apps/polyscanner`:

```
sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp [-e LD_LIBRARY_PATH=/research/signals/lib -e OMP_NUM_THREADS=2 -e OPENBLAS_NUM_THREADS=2] \
  -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" polyscanner-research python3 /research/signals/<NN_script>.py
```

- Stages 05, 06, 08 and 09 need the bracketed environment variables.
- **Stage 03 procedure:** `03_skill.py` supports `-e SIG_SCAN_ONLY=1`. Run it first, freeze V0 / CAP / N_MIN, then build; copy `results/skill_thresholds.csv` into `signals_lib.SKILL_CUTS` before `04_features.py`.
- **Kept caches** (`cache/`, 1.2 GB): `markets.parquet`, `features/`, `decay/`, `preds_*.parquet` — enough to re-run 05–09 directly.
- **Deleted caches:** `wm_resolved.parquet`, `wallets.parquet` (01, ~50 min), `fills/` (02, ~60 min), `mk_known.parquet`, `skill_weekly_*.parquet` (03, ~15 min) and `decisions.parquet` (04). They regenerate in that order (04 takes ~100 min on a loaded host).
- **Other environment variables:** `SIG_FAMILIES` reruns a subset of families in 05; `SIG_BUCKETS` limits 04 for a smoke test.
