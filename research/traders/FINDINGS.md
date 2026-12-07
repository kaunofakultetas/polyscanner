# traders — Who trades on Polymarket?

A taxonomy of all 2,651,518 wallets on the clean V1 tape (1,203,479,273 fills, 2022-11-21 → 2026-04-28). It covers their behavior and results, a markout-based informedness score, insider/anomaly patterns, cohorts, and production rules.

## Executive summary

- **Activity and profit are extremely concentrated.**
  - 0.42% of wallets (11,262 with ≥10k fills) do 50.0% of all volume. They are the only fill-count bucket that makes money (+$262.7M resolved PnL).
  - The top 1% of wallets do 77% of volume and take 88% of all profits.
  - Only 29.8% of wallets are net profitable on resolved markets.
- **Who wins:**
  - `pro_trader`: 4,793 wallets (0.18%), 33.8% of volume, **+$187M** (non-updown +$189M, 95% CI [+122M, +272M]).
  - `market_maker`: +$33M (+$27M [19, 33] non-updown, +$5.9M [5.3, 6.6] updown).
  - `hft_updown_bot`: +$26.2M [24.6, 27.7] in updown.
  - `arbitrageur`: +$17M.
- **Who loses:**
  - `active_retail`: −$158M (non-updown −$142M [−203, −88]).
  - `casual`: −$68M; `category_specialist`: −$27M; `updown_retail`: −$12M.
  - Whales are about flat (−$5M, CI [−58, +46]).
- **PnL transfer between archetypes** (every maker fill paired with its taker):
  - Pro-trader makers take $59.6M from active-retail takers, $23.4M from casual and $22.5M from whales.
  - Market makers take $26.4M from active retail and $15.3M from casual, but lose $19.8M to pro-trader takers.
  - In updown, bot maker fills take $7.2M from updown retail.
- **Markouts separate the groups before resolution.**
  - Retail taker fills lose −198 bp (active) and −338 bp (casual) of notional by resolution, and are already −75 / −113 bp at +1h.
  - Pro-trader taker fills are +36 bp at +1h and +103 bp at resolution.
  - Small longshot taker fills are the worst trade on the platform (−1,252 bp).
- **Informedness persists, but only in the top decile.**
  - Top decile of the pre-2026 +1h markout t-score: **+154 bp [91, 223]** on 2026 taker flow at resolution. Bottom decile: −109 bp (non-updown).
  - A score from a wallet's first week alone still works: its top decile earns +99 bp [28, 172] afterwards. A first-week PnL score does not separate wallets (+24 bp [−52, 97]).
  - All of these are gross of fees.
- **No insider edge found.**
  - Fresh wallets' big longshot bets win *less* often than the price implies: win/price is 0.74–0.94 in every stake bucket (≥$10k: 8.1% wins vs 10.9c paid).
  - Clusters of new wallets on the same token do no better (0.78–0.84).
  - A logistic insider score fitted on 2022–2025H1 adds no out-of-sample information (test log-likelihood gain −0.0008 per episode).
  - Copying such bets 5 minutes later loses 24–71%.
- **Losers churn more than winners.** With controls, and compared with wallets that had no resolved outcome yet:
  - Positive first-30-day PnL: odds ratio 2.91 [1.96, 4.32] of still trading after day 30.
  - Negative first-30-day PnL: 1.60 [1.16, 2.19].
  - Wallets that started in updown churn most (odds ratio 0.42).
- **Production rules work from WalletMarket alone.** Archetype rules computed only from WalletMarket aggregates reproduce the research labels for 99.6% of wallets and 93.9% of volume (spec below).

## Data and methods

**Pipeline** (`research/traders/`, rerun everything with `run.sh all`). Each step runs in one throwaway `polyscanner-research` container with DuckDB at 2 threads / 8 GB and spill capped at 4 GB.

| step | script | what it does |
|---|---|---|
| 1 | `01_build_tape.py` | Wallet dictionary (wallet id ordered by first trade); trades_v re-keyed to integers and bucketed by wallet (scratch); market dictionary with first/last fill and last maker price; check that rows, $ and PnL legs equal trades_v |
| 2 | `02_wallet_tables.py` | Per (wallet, market) table (checked against the shared `wallet_market` to 1e-7); activity profile; wallet × month; first-30-day table; 12.2M entry episodes; deletes the scratch tape |
| 3 | `03_wallet_features.py` | The 134-column feature table; deletes its scratch inputs |
| 4 | `04_segments.py` | Archetypes, tags, k-means check, archetype PnL with event-bootstrap CIs, CSV extracts |
| 5 | `05_market_pass.py` | One pass over trades_v in 24 block chunks: minute bars and forward prices, per-wallet markout sums, maker↔taker PnL flows |
| 6 | `06_markouts.py` | Markout tables, informedness score, two out-of-sample tests |
| 7 | `07_counterparty.py` | Archetype × archetype PnL matrix and net transfers |
| 8 | `08_insiders.py` | Fresh-wallet longshot bets, clusters, insider score (design / validation / one-shot test) |
| 9 | `09_lifecycle.py` | Cohorts, retention, cohort PnL, churn, concentration |
| 10 | `10_production_rules.py` | Archetype rules from WalletMarket only, and their agreement with step 4 |

**PnL** is exact (brief rule 3):
- Resolved PnL = Σcash + win1·Σtok1; maker PnL uses the maker rows' legs.
- Summed over everything, the residue is −$1.30M on $54.5B of resolved volume (tape rounding).
- **Fees are not on the tape.** Taker PnL and taker markouts are therefore upper bounds; updown charged taker fees in 2025–26.

**Confidence intervals** use a Poisson bootstrap:
- over events for PnL, counterparty and insider tables;
- over wallets for the informedness validation (see limitations).

Updown (`crypto_updown`) and all other categories ("other") are never pooled.

**Markouts.** For a fill at second t with token1-equivalent price p1 and direction long1:
- P_h is the token-weighted VWAP of the market's last maker-fill minute bar in [minute(t), minute(t)+h].
- If the market is resolved and its last fill is before t+h, P_h = win1. Horizons past the tape end are censored.
- mo_h = long1·(P_h − p1); bp = Σ tok·mo / Σ usd.
- Horizons: 5m, 1h, 1d, and resolution.
- Markouts are measured against the fill's own price, so takers pay the spread in these numbers.

## 1. The wallet feature table (Q1)

`cache/wallet_features.parquet` has 2,651,518 wallets × 134 columns. Extracts:
- `results/wallet_features_sample1pct.csv`: 26,516 wallets (`wid % 100 == 7`).
- `results/wallet_features_top.csv`: top 500 by volume, plus top and bottom 250 by PnL.

Column groups:
- **Activity:** span_days, active_days, active_months, n_markets, n_events, n_trades, trades_per_active_day.
- **Size:** usd_vol, mean/median/p90/max trade size.
- **Role and two-sidedness:** maker_share, two_sided_share, round_trip_ratio, both_outcomes_share.
- **Hold vs exit:** hold_share, hold_ratio.
- **Category mix:** share_<category>, cat_entropy, top_category(_share), negrisk_share.
- **Time profile:** h00…h23 (UTC hours), d0…d6 (weekdays), hour_entropy, peak_hour_utc, weekend_share, burstiness, rapid_gap_share.
- **Results:** pnl, pnl_maker, pnl_taker, pnl_updown, pnl_other, roi, pnl_per_vol, win_rate, upnl, max_longshot_win.
- **Diversification:** eff_markets, hhi_events, set_share, n_set_events.
- **Entry prices:** px_*; held-position hp_* is added in step 4.

The median wallet made 24 fills worth $707 in 10 markets over 5 active days, with a median fill of $10. For wallets with ≥10 fills the median is 43 fills, $1,252 and 19 markets. `seg_feature_quantiles.csv` has p10/p50/p90/p99 for every feature.

| lifetime fills | wallets | share | volume share | resolved PnL | % profitable |
|---|---:|---:|---:|---:|---:|
| 1 | 179,368 | 6.8% | 0.06% | −$12.7M | 35.0% |
| 2–10 | 690,097 | 26.0% | 1.4% | −$38.4M | 27.8% |
| 11–100 | 1,312,296 | 49.5% | 10.3% | −$77.7M | 29.7% |
| 101–1k | 391,897 | 14.8% | 16.1% | −$114.3M | 30.6% |
| 1k–10k | 66,598 | 2.5% | 22.1% | −$20.9M | 31.2% |
| 10k+ | 11,262 | 0.4% | 50.0% | +$262.7M | 47.2% |

Market makers (360M fill rows) and updown bots (347M) together generate 58% of all fill rows.

## 2. Segmentation (Q2)

Rules, first match wins (`04_segments.py:RULES`, `results/seg_rules.csv`):

| archetype | rule |
|---|---|
| market_maker | ≥1,000 fills, maker_share ≥0.75, two_sided_share ≥0.5, round_trip_ratio ≥0.25 |
| hft_updown_bot | updown share ≥0.8, ≥5,000 fills, ≥100 fills per active day, UTC-hour entropy ≥0.85 |
| arbitrageur | set_share ≥0.3 over ≥5 neg-risk set events (≥3 outcomes of one event entered within 1h); or both outcomes bought in ≥50% of ≥20 markets with hold_ratio <0.3 |
| insider_like | ≤10 markets, span ≤60 days, one won longshot (held VWAP <20c, non-updown) of ≥$10k that is ≥half of its profit. **Ex post, descriptive only.** |
| pro_trader | ≥5,000 fills, ≥$100k volume, UTC-hour entropy ≥0.85 |
| whale | ≥$1M volume, or median fill ≥$2k over ≥20 fills |
| updown_retail | updown share ≥0.8 |
| category_specialist | ≥20 markets, ≥90% of volume in one named non-updown category |
| active_retail | ≥20 markets or ≥$10k volume |
| casual | everyone else |

| archetype | wallets | vol share | vol share updown / other | maker share | resolved PnL | PnL updown / other | median wallet PnL | % profitable | bp of volume |
|---|---:|---:|---|---:|---:|---|---:|---:|---:|
| pro_trader | 4,793 | 33.8% | 11.2% / 38.0% | 0.56 | +$187.3M | −1.4M / +188.8M | +$249 | 52% | +98 |
| active_retail | 718,996 | 18.8% | 5.4% / 21.2% | 0.29 | −$158.1M | −16.1M / −141.9M | −$4.9 | 34% | −175 |
| whale | 5,112 | 15.2% | 3.2% / 17.3% | 0.39 | −$7.1M | −1.8M / −5.3M | $0 | 44% | −8 |
| market_maker | 6,315 | 10.7% | 15.4% / 9.9% | 0.87 | +$32.8M | +5.9M / +26.9M | −$14 | 45% | +55 |
| hft_updown_bot | 9,002 | 6.8% | 43.5% / 0.1% | 0.44 | +$25.0M | +26.2M / −1.2M | −$232 | 35% | +64 |
| category_specialist | 136,054 | 5.1% | 0.1% / 6.0% | 0.27 | −$27.4M | −1.3M / −26.2M | −$5.3 | 41% | −101 |
| arbitrageur | 8,247 | 4.1% | 1.8% / 4.5% | 0.32 | +$16.7M | +1.5M / +15.3M | −$11 | 27% | +74 |
| updown_retail | 294,919 | 3.0% | 19.3% / 0.1% | 0.30 | −$12.4M | −10.4M / −2.0M | −$10 | 25% | −72 |
| casual | 1,467,795 | 2.4% | 0.2% / 2.8% | 0.22 | −$68.0M | −2.6M / −65.4M | −$0.6 | 27% | −511 |
| insider_like | 285 | 0.06% | — | 0.31 | +$9.9M | — / +9.9M | +$20,706 | 92% | +2,724 |

Event-bootstrap CIs per archetype × group are in `seg_archetype_pnl_ci.csv`, for example:
- pro_trader other +$188.8M [122, 272]
- active_retail other −$141.9M [−203, −88]
- casual other −$65.4M [−83, −52]
- hft_updown_bot updown +$26.2M [24.6, 27.7]
- market_maker updown +$5.9M [5.3, 6.6]
- whale other −$5.3M [−58, +46]

Maker vs taker split of PnL:
- pro_trader: +$106M maker / +$82M taker
- market_maker: +$26M / +$7M
- active_retail: −$26M / −$132M

**Unsupervised check.** K-means on 20 standardized log features, with a sample stratified at ≤20k wallets per archetype (113,654 wallets):
- Silhouette peaks at k = 4 (0.16): the population is a continuum, not clean clusters.
- Agreement with the rules: ARI 0.23–0.25, NMI 0.35–0.37.
- The professional archetypes come back as clusters: 85% of hft_updown_bot and 75% of pro_trader fall in one cluster each.
- Retail archetypes spread over several clusters, as expected when rules cut through a continuum (`seg_cluster_*`).

**Who profits from whom** (`cp_matrix_other.csv`, `cp_matrix_updown.csv`, `cp_archetype_net.csv`). Each maker fill is paired with the opposite-side takers of its (market, second):
- 99.99% of maker $ is paired: 72.9% with a single taker, the rest split pro-rata.
- Nets computed from exact pairs only agree in sign and size.

| archetype (non-updown) | PnL as maker | PnL as taker | net [95% CI] |
|---|---:|---:|---|
| pro_trader | +$106.8M | +$83.2M | +$190.0M [120, 260] |
| market_maker | +$21.1M | +$5.8M | +$26.9M [20.4, 32.6] |
| arbitrageur | +$6.8M | +$8.4M | +$15.2M [12.8, 17.7] |
| insider_like | +$2.4M | +$7.5M | +$9.9M [4.5, 15.1] |
| whale | +$3.6M | −$9.5M | −$5.9M [−54, +44] |
| category_specialist | −$7.5M | −$18.5M | −$25.9M [−34, −20] |
| casual | −$30.3M | −$34.9M | −$65.2M [−82, −52] |
| active_retail | −$21.7M | −$119.9M | −$141.7M [−205, −93] |

Updown nets:
- hft_updown_bot +$25.8M [24.5, 27.3] (+$7.0M as maker, +$18.8M as taker)
- market_maker +$5.5M
- active_retail −$16.0M
- updown_retail −$10.0M [−11.9, −8.1]

## 3. Markouts (Q3)

Tables: `mo_by_archetype.csv` and `mo_curves.csv` (role × group × fill size × price paid). Taker fills in non-updown markets, bp of notional:

| archetype | +5m | +1h | +1d | resolution |
|---|---:|---:|---:|---:|
| pro_trader | +26 | +36 | +63 | +103 |
| market_maker | +67 | +74 | +94 | +94 |
| arbitrageur | +35 | +40 | +42 | +60 |
| whale | −38 | −20 | −27 | −18 |
| category_specialist | −54 | −63 | −89 | −95 |
| active_retail | −51 | −75 | −107 | −198 |
| casual | −59 | −113 | −285 | −338 |
| updown_retail (in non-updown markets) | −309 | −437 | −544 | −791 |

Other markout results:
- **Updown takers:** hft_updown_bot +90 bp, market_maker +69, updown_retail −110, active_retail −364.
- **Makers in non-updown markets:** market_maker +53 bp at resolution, pro_trader +105.
- **By price paid:** small (<$10) taker fills below 10c lose −1,252 bp at resolution; fills at ≥90c make +187 bp. Small longshot takers pay the favorite-longshot bias.

**Informedness score** = t-statistic across markets of the wallet's per-market mean taker markout. It needs ≥20 fills and ≥5 market observations.

Out-of-sample results (`mo_score_validation.csv`): resolution edge of the evaluation-window taker flow in bp, 95% CI bootstrapped over wallets.

| design and score basis (non-updown) | bottom decile | deciles 1–8 | top decile |
|---|---|---|---|
| calendar: pre-2026 +1h → 2026 | −109 [−246, −47] | −110 … +38 | **+154 [91, 223]** |
| calendar: pre-2026 +1d → 2026 | −152 [−246, −73] | −121 … +97 | +134 [84, 190] |
| calendar: pre-2026 resolved PnL (resk) → 2026 | −107 [−193, −35] | −169 … +113 | +134 [85, 190] |
| fresh: first week +1h → later | −102 [−266, −12] | −247 … +32 | **+99 [28, 172]** |
| fresh: first week +5m → later | −64 | −161 … +30 | +104 [40, 176] |
| fresh: first week resolved PnL (rese) → later | −72 | −125 … +71 | +24 [−52, 97] |

- **Updown:** the top decile is equally persistent (+140 to +168 bp in every design), which is roughly the size of 2025–26 taker fees.
- **Shape:** the relationship is not monotone. The signal sits in the top decile (t ≥ about 0.6 non-updown, ≥ about 1.5 updown).
- **Fresh wallets:** markouts are the better early indicator; first-week PnL does not separate them.
- **Coverage:** 1,016,373 wallets are scorable; 2,785 have t_1h ≥ 3 (457 of them pro_trader, 1,320 active_retail).

## 4. Insider / anomaly patterns (Q4)

Definitions:
- **Entry episode:** a wallet's buys of one token within 24h of its first buy (6.66M episodes with stake ≥$50 and VWAP ≤50c).
- **Fresh:** wallet ≤7 days old with ≤2 prior markets.
- **Longshot:** VWAP ≤20c.
- Non-updown unless stated.

Results:
- **Win rate vs price paid** (`ins_longshot_fresh_stake.csv`, event-bootstrap CIs). Every bucket is below 1: longshots are overpriced, and fresh wallets do not beat that.

  | stake bucket | win rate | price paid | win/price |
  |---|---|---|---|
  | fresh, $2k–10k | 6.6% [4.5, 9.2] | 8.7c | 0.75 |
  | fresh, ≥$10k | 8.1% [4.8, 13.2] | 10.9c | 0.74 |
  | non-fresh, ≥$10k | 11.1% | 14.2c | 0.78 |
- **Clusters** (`ins_cluster.csv`): with 0 / 1 / 2–3 / ≥4 other fresh wallets on the same token in the prior 24h, win/price is 0.84 / 0.78 / 0.75 / 0.78.
- **By market type** (fresh, ≥$2k), win/price:
  - by category: other 1.08 [0.51, 1.71], sports 0.90, crypto_other 0.57, politics 0.63, economics 0.08, culture 0.16;
  - neg-risk 0.59 vs binary 0.90;
  - entered <1h before the scheduled end: 1.01.
- **Score:** a logistic model of `won` with the copy price's log-odds as an offset. Features: fresh, age, prior markets, price, clusters, neg-risk, hours to end, category.
  - No coefficient is significant.
  - Log-likelihood gain per episode: +0.004 design, +0.002 validation, **−0.0008 on the one-shot 2026 test**.
- **Simple flag** "fresh & paid ≤20c & running stake ≥$1k" (design / validation / test):

  | | design | validation | test |
  |---|---|---|---|
  | flags per month | 253 | 432 | 806 |
  | win/price | 0.79 | 0.48 | 1.21 (win 11.7% [6.5, 16.8] vs 9.7c paid) |
  | copy return at +2c | −50% | −71% | −24% [−61, +13] |

  The ≥$5k variant (27–113 flags per month) shows the same pattern with wider CIs.

Conclusion: on this tape, fresh-wallet longshot betting carries no information at population level. Individual famous wins exist (`ins_top_fresh_longshot_wins.csv`), but they cannot be told apart in advance.

## 5. Lifecycle (Q5)

- **Cohorts** (`lc_cohorts.csv`, `lc_retention.csv`):
  - New wallets per month went from under 2k (2023) to 161k (2024-10) and 233k–259k (2026-01 to 03).
  - Share still active 1 / 3 / 12 months later is typically 44–66% / 20–40% / 10–24%.
- **Cumulative PnL** (`lc_cohort_pnl*.csv`, `lc_archetype_pnl_quarter.csv`):
  - Every cohort since 2025-09 is net negative on non-updown markets (−$12 to −$139 per wallet).
  - The 2025-05 to 2025-08 cohorts are positive (+$219 to +$326 per wallet).
- **Churn** (`lc_churn_*.csv`; logit on 1.5M wallets, cohort-clustered errors). Odds of still trading, relative to wallets with no resolved outcome yet:

  | first-30-day outcome | past day 30 | past day 90 |
  |---|---|---|
  | winners | 2.91 [1.96, 4.32] | 2.47 |
  | losers | 1.60 [1.16, 2.19] | 1.53 |
  | updown-first wallets | 0.42 [0.31, 0.57] | — |

  Losers churn more than winners; newcomers who have seen no outcome yet churn most.
- **Concentration** (`lc_concentration.csv`):
  - The top 1% of each month's active wallets did 28–59% of monthly volume in 2023 and 74–88% in 2025–26.
  - Top 0.1%: 47–63%. Gini 0.95–0.98.
  - Updown is just as concentrated (top 1%: 71–84%).

## Robustness and limitations

- **Tape integrity checks:**
  - Rows, $ and PnL legs are identical to trades_v.
  - Per-wallet totals match `wallet_market` to 1e-7.
  - Counterparty pairing covers 99.99% of maker $, and maker + taker PnL equals the zero-sum residue exactly.
- **Fees are absent.** Taker PnL and markouts are upper bounds. The updown top-decile informedness (~+150 bp) is about the size of taker fees in 2025–26.
- **Informedness CIs are too narrow.** They are bootstrapped over wallets because event-level evaluation needed a second tape pass, which was dropped to protect the shared disk. That understates uncertainty when wallets share events; the evidence is the decile ordering repeated across 8 score bases. A wallet×market spanning chunks of the market pass counts once per chunk in the across-market t-statistic.
- **Multiple testing.** Many variants were scanned (4 bases × 2 designs × 2 groups; a 15-term insider model). The insider test period was touched once.
- **Resolution timing.** Resolution time is proxied by the last fill. Markets resolved after the tape end count as unresolved here: about 98% of markets whose last fill is before 2026-04-15 are resolved, about 0% after 2026-04-16.
- **Archetypes are descriptive.** They use lifetime history, and insider_like is ex post by construction.
- **Entry-price columns.** `px_*` counts a sale of a 5c token as a 95c buy of its complement. Use `hp_*` (held positions) for longshot/favorite profiles.

## Production spec

Tables used: `analytics_walletmarket` (WalletMarket), `analytics_walletstats` (WalletStats), `analytics_marketstats`, `polyscanner_market`, `polyscanner_marketresolution`. win1 = 1 when winning_index = 0, 0 when it is 1, NULL otherwise.

### A. WalletStats.archetype (nightly, in rebuild_wallet_stats)

Inputs per wallet, all from WalletMarket w, joined to polyscanner_market m, analytics_marketstats s and the resolution:

```sql
n_trades            = sum(w.n_trades)
usd_vol             = sum(w.usd_vol)
n_markets           = count(*)
maker_share         = sum(w.usd_maker) / nullif(sum(w.usd_vol), 0)                          -- existing column
updown_share        = sum(w.usd_vol) FILTER (WHERE s.category = 'crypto_updown') / nullif(sum(w.usd_vol), 0)
two_sided_share     = avg((w.tok_long1 > 0 AND w.tok_short1 > 0)::int)
round_trip_ratio    = sum(least(w.tok_long1, w.tok_short1)) / nullif(sum(greatest(w.tok_long1, w.tok_short1)), 0)
span_days           = extract(epoch FROM max(w.last_at) - min(w.first_at)) / 86400
fills_per_span_day  = n_trades / greatest(span_days, 1)
mean_fill           = usd_vol / nullif(n_trades, 0)
top_cat_share_vol   = max over category c of sum(w.usd_vol) FILTER (WHERE s.category = c) / usd_vol
top_category_vol    = that argmax category   -- NOT the existing top_category (a mode by market count)
pnl                 = pnl_resolved                                                             -- existing column
q_held (per market) = CASE WHEN w.tok1 >= 0 THEN w.ptok_long1 / nullif(w.tok_long1, 0)
                           ELSE 1 - w.ptok_short1 / nullif(w.tok_short1, 0) END
max_longshot_win    = coalesce(max(w.cash + w.tok1 * win1) FILTER (WHERE win1 IS NOT NULL
                        AND s.category <> 'crypto_updown' AND q_held < 0.2 AND w.cash + w.tok1 * win1 > 0), 0)
-- neg-risk set trades: group the wallet's neg-risk markets by (address, m.event_id)
set_event           = count(*) >= 3 AND max(w.first_at) - min(w.first_at) <= interval '1 hour'
n_set_events        = number of set events
set_share           = sum(usd_vol of the set events' markets) / usd_vol
```

Rules, first match wins. Validated in `10_production_rules.py` / `prod_agreement.csv`: 99.62% of wallets and 93.9% of volume get the research label.

| # | archetype | condition | recall / precision vs research |
|---|---|---|---|
| 1 | market_maker | n_trades ≥ 1000 AND maker_share ≥ 0.75 AND two_sided_share ≥ 0.5 AND round_trip_ratio ≥ 0.25 | 1.00 / 1.00 |
| 2 | hft_updown_bot | updown_share ≥ 0.8 AND n_trades ≥ 5000 AND fills_per_span_day ≥ 100 | 0.87 / 0.90 |
| 3 | arbitrageur | set_share ≥ 0.3 AND n_set_events ≥ 5 | 0.29 / 1.00 |
| 4 | insider_like | n_markets ≤ 10 AND span_days ≤ 60 AND max_longshot_win ≥ 10000 AND max_longshot_win ≥ 0.5·greatest(pnl, 0) | 1.00 / 1.00 |
| 5 | pro_trader | n_trades ≥ 5000 AND usd_vol ≥ 100000 | 1.00 / 0.85 |
| 6 | whale | usd_vol ≥ 1000000 OR (mean_fill ≥ 5000 AND n_trades ≥ 20) | 0.67 / 0.87 |
| 7 | updown_retail | updown_share ≥ 0.8 | 1.00 / 0.99 |
| 8 | category_specialist | n_markets ≥ 20 AND top_cat_share_vol ≥ 0.9 AND top_category_vol NOT IN ('other', 'crypto_updown') | 1.00 / 0.99 |
| 9 | active_retail | n_markets ≥ 20 OR usd_vol ≥ 10000 | 1.00 / 1.00 |
| 10 | casual | otherwise | 1.00 / 1.00 |

Notes:
- **`details.two_share` is not the same metric.** The existing field (2·Σmin($long, $short)/$vol) is a volume-weighted cousin of round_trip_ratio and was not validated. Compute two_sided_share and round_trip_ratio as above.
- **What production cannot compute from WalletMarket.** The research rules also gate hft_updown_bot and pro_trader on UTC-hour entropy, and use the median fill and "both outcomes bought". Hence the substitutes above: fills per span day instead of per active day, and the mean fill with a $5k cut.
- **Recovering arbitrageur recall** needs a schema change:
  - add `usd_buy1` / `usd_buy2` (buys of token1 / token2) to WalletMarket;
  - add the branch: share of markets with usd_buy1 > 0 AND usd_buy2 > 0 ≥ 0.5, AND n_markets ≥ 20, AND Σ|tok1| / Σgreatest(tok_long1, tok_short1) < 0.3.
- **insider_like is ex post.** Show it as a label, never as a signal.
- **Store the inputs in `details`:** two_sided_share, round_trip_ratio, fills_per_span_day, set_share, n_set_events, max_longshot_win, top_cat_share_vol.

### B. WalletStats.informed_score (nightly)

1. **Minute bars** per market from maker rows: vwap = Σ(p1·token_amount)/Σtoken_amount per (condition_id, date_trunc('minute', time)). p1 = price for token1 rows, 1 − price for token2 rows.
2. **Markout per fill.** For each taker row outside crypto_updown in the trailing 365 days:
   - P_1h = vwap of the last bar in [minute(t), minute(t)+60 min];
   - if the market resolved and its last trade was before t+1h, P_1h = win1;
   - mo = long1·(P_1h − p1), where long1 = +1 for BUY token1 or SELL token2.
3. **Score.** Take the mean mo per (wallet, market). Then informed_score = mean / (sd / √n_markets) across the wallet's markets. Require ≥20 taker fills and ≥5 markets, else NULL. Compute an updown variant separately.
4. **Tier.** `informed` = top decile of the nightly distribution (research cut: t ≥ 0.63 non-updown, ≥ 1.56 updown).
   - For wallets under 7 days old, compute the same score on their first-week fills (≥10 fills, ≥3 markets).
   - In the research, the top decile of that first-week score out-performed later by +99 bp; a first-week PnL score did not.

### C. WalletStats.insider_score

No score is justified: it showed no out-of-sample information.

Instead, expose a descriptive flag `details.fresh_longshot = true`:
- **Trigger:** a wallet ≤7 days old with ≤2 prior markets accumulates ≥$1,000 on one token at a running VWAP ≤0.20 within 24h of its first buy there.
- **Base rate:** about 400–800 flags per month in 2025–26.
- **Track record:** historically these bets win at 0.5–1.2× the price paid.
- **Wording:** label it "unusual", not "informed".

### D. Refresh and API

- **Refresh:** nightly with the existing rebuild (archetype, informed_score, flags); cohort and concentration tables monthly.
- **Wallet profile API fields:** address, archetype, archetype_inputs (details), first_at, last_at, span_days, n_markets, n_trades, usd_vol, maker_share, updown_share, two_sided_share, round_trip_ratio, top_category, pnl_resolved, pnl_maker, pnl_taker, roi, win_rate, informed_score, informed_tier, informed_score_updown, fresh_longshot, skill_score/skill_tier (signals study), plus per-category volume and PnL split updown/other.

## Files and regeneration

- **Results:** `research/traders/results/*.csv` (6.8 MB).
- **Scripts:** `research/traders/01…10_*.py`, `traders_common.py`, `run.sh`.
- **Cache kept** (5.6 GB, gitignored): `wallets`, `markets`, `wallet_features`, `wallet_activity`, `wallet_month`, `wallet_first30` and `wallet_archetypes` (.parquet), plus `markouts/`, `fwd/`, `cp/` and `insider/`. That is enough to rerun steps 04 and 06–10.
- **Regeneration:** the pipeline deletes its scratch data (int tape, per-(wallet, market) table, parts, bars). `run.sh all` regenerates everything from `_DOWNLOAD` and the shared `wallet_market` cache in about 12 h on a contended host.
