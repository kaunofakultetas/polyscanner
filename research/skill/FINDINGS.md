# Skill on Polymarket — is it real, does it persist, how to measure it at decision time

## Executive summary
- **It is a closed game with a small group of winners.** Outside crypto up/down markets (the "rest" universe): 2.34M wallets, $45.7B turnover, **31.8% profitable**. Median wallet PnL is −$1.36 (10th percentile −$167, 99th +$2,747). The market-wide pooled ROI is −0.003% [−0.008%, +0.003%], so total PnL nets to about zero. Crypto up/down: 684k wallets, $8.8B, 33.5% profitable.
- **Profits are extremely concentrated.** Gini of profits is 0.975. The top 1% of winners take 81% of all profits; the top 1,000 wallets take 60%.
- **Who funds whom.** Wallets with under $100k turnover lose $228M in total (ROI −1.3% to −22%). Wallets with over $10M turnover win +$183M [$109M, $293M], ROI +0.96%. Pure takers (<5% maker share) lose −$129M [−$177M, −$85M]; wallets with 50–75% maker share win +$118M [$82M, $156M]. In up/down, the 94 wallets with over $10M turnover win +$27.6M [$25.7M, $29.2M], and 95% of them are profitable.
- **Skill is real, but held by a minority.** The spread of wallet t-statistics is 2.3× what chance would produce once each wallet's own "true" skill is set to zero.
  - Share of genuinely skilled wallets (Barras–Scaillet–Wermers method): about **6–7% in rest** (false-discovery rate 21% at γ = 0.05); a reliably unskilled tail of about 26–31%.
  - Crypto up/down: about 1.5% skilled, except among wallets with ≥1,000 windows traded (13.7% skilled, FDR 6.6%).
  - Pure forecasting skill (entry-price null) is barely distinguishable from luck, except at ≥1,000 events. Most measurable skill is trading and spread capture.
- **It persists out of sample.** All 26 candidate scores rank next-quarter results positively in 9–10 of 10 quarters (mean rank correlation of 0.04–0.07 with next-quarter edge). Predictive power depends mostly on sample size: none below 10 events, about 0.06 at 20–49, about 0.12 at 100–299, and 0.22–0.26 at 300+.
- **Recommended score** (tstat_roi_g): the cluster-robust t-statistic of ROI, with its variance floored by what fair prices alone would produce, and only for wallets whose price-anchored edge is positive.
  - Rest, top 1,000 wallets, next-quarter pooled ROI: **+1.89% [1.31, 2.42]** in the 2023–25 selection quarters and **+2.57% [2.16, 2.93]** in the 2026 hold-out. Edge is 0.85 / 1.20 probability points.
  - Crypto up/down: +1.04% [0.81, 1.26] and +1.40% [1.32, 1.48].
  - The signals score's top 1,000 (rest): +1.08% [0.50, 1.88] and +1.48% [−0.95, 3.90].
- **Market makers carry the most persistent skill, but it is spread capture.** Maker-style wallets: 24% of eligible turnover, ROI +0.85%, and 96% of their PnL is locked in by closing trades. Their top decile's next-quarter ROI is +1.77% [1.42, 2.17], but only +0.6% on positions actually held to resolution.
  - Directional wallets are the only group whose past score predicts future held-position returns (rank correlation 0.06–0.10). Their top decile still makes ≈0% after a 1–2% cost. So wallet skill is a weak signal about outcomes.
- **Category-specific scores help in some categories.** Category-only scores beat the overall score in crypto_other (rank correlation 0.12 vs −0.06 in hold-out), weather (0.14 vs 0.08) and economics (in selection). They do not help in politics or culture. Sports shows no persistence at all (≈0.01).
- **Recency weighting does not help.** 365-day and 90-day half-life versions are no better than undecayed ones (0.055 vs 0.055 in selection; 0.045/0.034 vs 0.045 in hold-out).

## 1. Data and definitions
- **Tape and cache.** trades_v, 1,203,479,273 fills. My (wallet, market, month) cache matches the shared wallet_market to within 23 fills and $1 of cash.
- **Resolution cut-off.** The market snapshot's resolutions stop around 2026-04-16. The last quarter ("2026Q2 stub") therefore only covers 04-01 to 04-16. Only 2 resolved markets straddle the cutover; they are dropped.
- **No lookahead.** A market's resolution time is taken as its last fill on the tape. A score as of time T uses only markets whose last fill is before T.
- **Units and clusters.** A wallet's sample unit is its position in one event (rest universe) or one scheduled end-minute (crypto up/down). All confidence intervals come from a Poisson bootstrap over these clusters.
- **Turnover** = Σ notional of all the wallet's fills. **ROI = PnL / turnover.** PnL / BUY notional is undefined for split-and-sell shorts (0.9% of wallet–market rows), so it is shown only for comparison.
- **Edge** = Σ long1·(win1 − p1)·usd / Σ usd: how many probability points the wallet's fills beat their own execution prices.
- **Round-trip vs carried PnL.** Round-trip gain = cash + p_net·tok1 (profit locked in by closing trades). Carried PnL = tok1·(win1 − p_net), the gain on positions held to resolution. p_net is the entry VWAP of the net position.
- **Next-quarter outcome.** Measured on the fills made *inside* the next quarter, valued at resolution. The classic "markets resolving in the window" outcome is reported as a robustness check.

## 2. Q1 — Distribution of outcomes
The tier tables with 95% cluster CIs are in results/q1_tiers_{volume,markets,maker,cohort}_{rest,updown}.csv; the headline numbers are in the summary above.
- **By cohort (rest):** wallets from 2023 or earlier +$15.7M [7.2, 24.9]; 2026 newcomers −$26.7M [−56.6, −2.2].
- **By category (rest):** sports $18.7B turnover, politics $9.1B, other $8.6B, crypto_other $5.2B. Share profitable ranges from 30% ("other") to 49% (crypto_other).
- **Share profitable has no CI.** It is a census of realized PnL; how much of it is luck is Q2's question.

## 3. Q2 — Skill vs luck (05_luck.py)
Wallets with ≥10 events: 881k in rest, 268k in up/down. Each wallet's t-statistic of per-event ROI is compared with two nulls:
- **Null A (pure luck at the wallet's own prices).** Each position held to resolution is replayed as a fair bet at the wallet's entry price, with one random draw per market shared by all wallets. Round-trip gains are kept as they are. This tests forecasting skill.
- **Null B (zero skill imposed).** Each wallet's returns are demeaned and events are resampled. This tests total skill, spread capture included.

| universe | real t > 2 | chance (A / B) | real t < −2 | chance (A / B) | SD of t: real vs A / B | skilled share (B, γ = 0.05) | FDR | unskilled share (B, γ = 0.2) |
|---|---|---|---|---|---|---|---|---|
| rest | 7.2% | 7.4% / 2.2% | 18.0% | 10.2% / 2.2% | 2.34 vs 2.08 / 1.00 | 5.9% | 21% | 26% |
| updown | 2.7% | 5.1% / 2.3% | 33.6% | 8.4% / 2.2% | 2.29 vs 1.70 / 1.00 | 1.5% | 47% | 44% |

- **Skill rises with activity (rest, null B):** at 300–999 events, 6.1% skilled (FDR 16%); at 1,000+ events, 6.9% (FDR 13%).
- **Forecasting skill (null A)** only exceeds chance at 1,000+ events (3.7%, FDR 28%).
- **Limitation:** null A treats the markets of a neg-risk event as independent, which is conservative.

## 4. Q3 — Persistence, walk-forward (06a_windows.py, 06b_walkforward.py)
- **Design.** Quarterly windows from 2023Q3 to the 2026Q2 stub. All choices were made on the 2023–2025 "selection" quarters; 2026Q1 plus the stub is the hold-out.
- **Candidates.** 26 scores were scanned: raw PnL, ROI, ROI on buys, win rate, edge (dollar-, share- and log-score-weighted, standardized), t-statistics, empirical-Bayes shrunk ROI and edge (plus 365- and 90-day half-life versions), pseudo-volume ratios, the signals score, maker/taker ROI, and the guarded t variants.
- **Eligible wallets.** ≥10 prior events, ranked at the window start.
- **Rank correlation with next-quarter edge, rest (selection / hold-out):**

| score | selection | hold-out |
|---|---|---|
| win rate | 0.074 | 0.103 |
| PnL | 0.071 | 0.057 |
| signals score | 0.068 | 0.068 |
| tstat_edge | 0.068 | 0.045 |
| tstat_roi | 0.067 | 0.051 |
| EB-shrunk ROI | 0.055 | 0.045 |
| EB-shrunk edge | 0.048 | 0.031 |

  CIs are about ±0.03–0.04. tstat_roi_g is lower here (0.019) because it drops negative-edge wallets, so its correlation is measured on a different population.
- **Top-1,000 next-quarter pooled ROI, rest (95% CI; the column heading is the period):**

| score | selection 2023–25 | hold-out 2026 | carried ROI (selection / hold-out) |
|---|---|---|---|
| tstat_roi_g | 1.89% [1.31, 2.42] | 2.57% [2.16, 2.93] | +1.5% / +0.4% |
| tstat_roi | 1.84% [1.30, 2.36] | 2.67% [2.34, 3.01] | +1.3% / +1.0% |
| EB-shrunk edge, posterior z | 2.12% [1.75, 2.59] | 2.19% [1.83, 2.55] | +0.9% / −2.4% |
| signals score | 1.08% [0.50, 1.88] | 1.48% [−0.95, 3.90] | +0.9% / −1.9% |
| PnL | 0.99% [0.64, 1.37] | 0.90% [0.25, 1.64] | |

- **Crypto up/down, top 1,000:** tstat_roi_g 1.04% / 1.40%; EB edge z 0.61% / 1.09%; signals score 1.05% / 1.41% [−0.82, 4.03]. Maker share is about 62%, and ROI of about 1% is **below the 1–2% taker fees** these markets charge.
- **Choice rule.** Best combined rank of top-1,000 ROI in the selection quarters across both universes, with positive carried ROI. The EB edge z score is close in rest but weak in up/down.
- **Minimum sample.** Rank correlation ≈0 below 10 events; recommend **≥20 events**.
- **Survival.** 40–78% of eligible wallets are still trading the next quarter (18% in the short stub).
- **Robustness.** Measuring outcomes on markets resolving in the window gives similar correlations (0.04–0.10) and top-decile ROI of 1.2–1.5%.

## 5. Q4 — Market makers vs forecasters (07_mm.py)
Wallet style is fixed from prior data only:
- **Maker-style:** maker share ≥0.5, two-sided ≥0.5, share of traded shares held to resolution ≤0.35, ≥20 markets.
- **Directional:** two-sided <0.25 and held share ≥0.5.
- **Mixed:** everything else.

Rest, as of 2026Q1:
- **Maker-style:** 29k wallets, ROI +0.85%. Round-trip PnL +$40.9M; carried PnL +$1.9M.
- **Mixed:** round-trip +$145M, carried −$137M.
- **Directional:** ROI −0.10%, carried −$16.9M.

Persistence and informativeness:
- Rank correlations are highest for maker-style wallets (0.08–0.12 in rest, ≈0.14 in up/down).
- Only for directional wallets does the past score predict next-quarter carried ROI (0.06–0.10). But their top decile's hold-out ROI is +0.25% [−0.62, 1.07], with carried ROI −0.2%.
- So for signals: the persistent skill is liquidity provision; information about outcomes is thin and does not survive costs.

## 6. Q5 — Category specialization (08_category.py)
Rank correlation with next-quarter edge in the same category (category-only / overall / hierarchical), selection → hold-out:

| category | selection | hold-out |
|---|---|---|
| crypto_other | 0.044 / −0.025 / −0.006 | 0.121 / −0.055 |
| weather | 0.106 / 0.026 / 0.104 | 0.141 / 0.083 |
| economics | 0.137 / 0.108 / 0.124 | 0.057 / 0.077 |
| politics | 0.028 / 0.047 / 0.044 | 0.078 / 0.068 |
| other | 0.053 / 0.061 | 0.084 / 0.069 |
| culture | 0.079 / 0.085 | |
| sports | ≈0.01 in all | |

The hierarchical version (category skill shrunk toward the wallet's own overall score) is never much worse than the better of the two.

## 7. Q6 — Recommended production score: tstat_roi_g
- **Definition:** see the production spec. Per universe; never pool crypto up/down with the rest.
- **Eligibility:** ≥20 resolved events (research used ≥10). For published "top wallet" lists, also require turnover ≥ $10k and dedupe wallets whose first fill falls in the same minute. This last filter is an untested heuristic.
  - Reason: the top of the as-of-cutover export (t = 50–115) is small wallets with near-zero variance, including sibling wallets created in the same minute.
- **Refresh:** daily, as markets resolve (incremental sums). Refit the pooled variance σ²_pool per stratum monthly.
- **Validation:** see §4. The guard (edge > 0) was added after inspecting the as-of-cutover export and the parent score's hold-out, so the hold-out is not untouched for this score.
- **Export:** results/top_wallets_{rest,updown}.csv (rank, address, score, raw edge, n_markets, n_units, volume, PnL, ROI, category focus and share, maker share, two-sidedness, held share, style, first and last fill).
  - Rest top 1,000: 633 mixed, 344 maker-style, 23 directional. Focus: sports 344, politics 241.
  - Parameters: results/q6_score_params_*.csv.

## 8. Production spec
Built on `trades` joined to `polyscanner_market` and `polyscanner_marketresolution`.
- win1 = 1 for winning_index 0, and 0 for winning_index 1. Any other payout vector (splits, near-0/1) is excluded.
- Per fill: p1 = CASE nonusdc_side='token1' THEN price ELSE 1−price; long1 = ±1; cash and tok1 exactly as in research_common.trades_v. On chain-era fills, subtract `fee` from cash.

**1. Per (address, market) running sums:**
- usd = Σ usd_amount
- cash, tok1
- l_usd = Σ long1·usd; lp_usd = Σ long1·usd·p1
- shl = Σ tok where long1 = 1; pl = Σ tok·p1 where long1 = 1; ps = Σ tok·p1 where long1 = −1; sh = Σ tok

**2. When a market resolves:**
- pnl = cash + win1·tok1
- e = win1·l_usd − lp_usd
- p_net = pl/shl if tok1 > 0, else ps/(sh − shl), clipped to [0, 1]
- vp = tok1²·p_net·(1 − p_net)

**3. Fold into (address, universe, cluster):** p_u += pnl, v_u += usd. The cluster is event_id; for crypto up/down it is the event's end-date minute.

**4. Per (address, universe):**
- n = #clusters, P = Σp_u, U = Σv_u, PP = Σp_u², PU = Σp_u·v_u, UU = Σv_u², E = Σe, VP = Σvp
- roi = P/U
- v_own = (PP − 2·roi·PU + roi²·UU)/U² · n/(n − 1)
- v_pool = σ²_pool[s]·UU/U², where s is the turnover stratum [0, 1k), [1k, 10k), [10k, 100k), [100k, 1M), ≥1M. σ²_pool is the median of (PP − 2·roi·PU + roi²·UU)/UU over wallets with n ≥ 5 in that stratum. Values at the cutover: rest 0.020 / 0.0020 / <1e-4 / 0.0135 / 0.0082; up/down 0.219 / 0.129 / 0.104 / 0.039 / 0.008.
- v = max((n·v_own + 5·v_pool)/(n + 5), VP/U²)
- **skill_t = roi/√v if E > 0 and n ≥ 20, else NULL.**

**API:** skill_t, its percentile in the universe, n, U, P, roi, edge = E/U, maker share, two-sidedness = 1 − Σ|l_usd|/U, held share = Σ|tok1|/Σsh, style, and the category-only and hierarchical variants for crypto_other, weather and economics. Hold-out quantiles of skill_t (rest): median 0.12–0.75 by stratum, 99th percentile 1.9–7.6.

## 9. Limitations
- **Off-tape events.** Wallet-to-wallet transfers and neg-risk conversions are not on the tape, which biases per-market PnL. The edge > 0 guard and event-level units mitigate this but do not remove it.
- **Short hold-out and survivorship.** The hold-out is only 2 quarters, the last of them 2 weeks; unresolved markets are excluded, which favours short-dated markets.
- **Multiple testing.** 26 variants were scanned. The guard was added after inspecting the export and the parent score's hold-out, so the hold-out is not untouched for the recommended score.
- **No fees modelled.** Up/down edges of about 1% are below realistic taker costs.

## 10. Reproduction
- **Pipeline:** DOCKER="sudo -n docker" sh research/skill/run.sh runs the steps in order. Heavy builds take about 6 h on a shared host. Steps 02 and 06a resume where they stopped.
- **Order of the cache builds.** 06a has two phases: "06a_windows.py next" reads wmm/, so run it before wmm/ is deleted. "06a_windows.py prior" and "pc" read wm_p*, and so do 04 and 05.
- **Kept cache:** cache/{markets,wallets,clusters}.parquet and cache/wf/ (5.7 GB), which steps 06b–10 read. Everything else was deleted; regenerate it with steps 01–06a.
