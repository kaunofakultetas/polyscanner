# Polyscanner research — shared brief

Every study under `research/` follows this brief. Read it fully before writing code.

## Goal

Find **exploitable, out-of-sample edge** in Polymarket and produce a **comprehensive picture of who trades there**.
Each study ends with concrete, reproducible definitions (scores, signals, rules) that the production system
(Django + TimescaleDB, `trades` hypertable) can compute continuously — see "Production spec" below.

## Studies and verdicts (2026-10-11)

| study | question | verdict | in production |
|---|---|---|---|
| [calibration](calibration/FINDINGS.md) | Is the price a calibrated probability? | Yes to first order; a small favorite–longshot bias measured at point-in-time prices. No recalibration rule survived trading costs out of sample. | `analytics/calibration.py`: live recalibration gaps, charged the measured fee |
| [crypto_updown](crypto_updown/FINDINGS.md) | Are the 5m–1d crypto Up/Down markets efficient? | Well calibrated, but a Binance fair value beats the price out of sample on 15m/1h/4h. The only profitable rule (+17% / +6% per $ net in TEST) is a stale-quote latency race: gone at ≥ 6 s delay and decaying. | `updown/`: live fair value per window, Binance feed |
| [updown_identify](updown_identify/FINDINGS.md) | Which asset and window is a chain-only up/down market? | The creating ERC-4337 account + a 86,064 s creation lead: 100% asset/horizon on held-out data, 99.81% exact window. Accounts rotate, so the registry needs a learning job. | `updown/`: registry, identify and learn jobs |
| [signals](signals/FINDINGS.md) | Does skilled / informed flow predict outcomes beyond the price? | A little (−0.75% log-loss), almost all in stale markets. Every trading rule lost after costs; the information half-life is ~5 min. | smart-money panel and scanner (`analytics/smart_money.py`) |
| [skill](skill/FINDINGS.md) | Is trader skill real, and does it persist? | Real in a minority (≈ 6–7% outside up/down) and persistent. The ROI t-score's top 1,000 earn +1.8–2.7% next quarter; most of it is spread capture, not forecasting. | `WalletStats.skill_score` (`analytics/skill.py`) |
| [traders](traders/FINDINGS.md) | Who trades, and who funds whom? | 0.4% of wallets do half the volume. Pro traders, market makers and bots win; retail funds them. Markout-informedness persists in the top decile. No insider edge was found. | `WalletStats.archetype` (`analytics/scores.py`) |
| [insiders_v2](insiders_v2/FINDINGS.md) | Can insider-like flow be detected in advance and followed after fees? (V2 era, out of sample) | No: 7 pre-registered follow rules all fail the one-shot test (best +5.8% [−12.6, +24.4]). Informed wallets do carry +2.3–3.5c per token at their own fills, but 70–85% of it is priced before a follower can buy 30 s later, and the rest is below the taker fee. | `fresh_longshot` stays a descriptive label |
| [favorites_v2](favorites_v2/FINDINGS.md) | Is buying favorites / the certainty discount profitable after the real fee schedule, at real fills? | No: the bias is real at the mid but smaller than the spread; the one design pass (up/down, after the close) fails its test (−0.51%). The exact V2 fee is θ·(1−p) per $ (θ 0.02–0.07 by category, rising in July). | fee model spec P1 |
| [structure_v2](structure_v2/FINDINGS.md) | Neg-risk set sums, nested ladders, young markets — structural mispricings after fees? | Mostly no: set baskets are closed within ~5 s by arbitrageurs; ladder violations are real (+9.6% per trade, audited) but worth ~$9/day market-wide; young-market Yes bias is small in V2 (+0.6 pp). | monitors only (specs P1–P3) |
| [uma_v2](uma_v2/FINDINGS.md) | After a UMA price proposal, before resolution — is buying the proposed outcome profitable? | No: the proposed outcome wins 99.95% (undisputed standard-adapter proposals never flipped; disputed ones end differently 29–48% of the time), but two-thirds of proposals arrive at ≥ 0.99 and bots buy within ~3 s; what is still cheap at +45 s is what gets disputed (every losing test trade). All 3 registered rules fail (best R3 +1.2% [−0.04, +2.44], driven by dust). | oracle state per market as data (spec §8) |
| [makers_v2](makers_v2/FINDINGS.md) | Where does providing liquidity earn after adverse selection? | Makers as a whole break even in V2 (−0.2% per $; the 1.1–1.5% half-spread is lost within an hour): a few persistent incumbents win, the rest lose; makers lose 3.5–4.5% to informed takers and earn 1–1.4% from retail. Two segments passed the one-shot test — new-market cheap-side stubs (~$11k/day market-wide after removing related-wallet flow, 87% taken by ~100 wallets) and deep up/down 5m favorite quotes (+1.0%, ~$5k/day, decaying) — neither operable without the CLOB API (blocked here). | monitors / counterparty toxicity (specs P1–P4) |

**Overall:** no automated strategy survived costs out of sample, except a closing latency race in crypto up/down that needs sub-second
execution. The 2026-10 V2-era studies confirm it on five more months of data with the exact fee each fill paid. The up/down blend
forecaster (`updown/blend.py`) does beat the market's log-loss out of sample (adopted 2026-10), but betting on it at the price our
pipeline sees (fills ≥ 15 s old) and at the real fills 30–120 s later returns about 0 after fees — its apparent edge was the
same latency race. What is real and measured is served as analytics: the fair value, the skill and archetype labels, the smart-money
panels. Load a study into the GUI with `manage.py load_research --study <name>` (cron job `load_research`).

## Environment (hard rules)

- The host runs docker and nothing else. **Never install anything on the host.** All code runs in throwaway
  containers of the `polyscanner-research` image (= the production `polyscanner-django` image + scipy,
  scikit-learn, statsmodels, lightgbm). Docker needs `sudo -n docker …` (run Bash with the sandbox disabled).
- Run template (from `/home/aula/apps/polyscanner`):

  ```
  sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
    -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
    polyscanner-research python3 /research/<study>/<script>.py
  ```

  `/research` is this folder (writable), `/download` is the read-only parquet tape.
- **Resource budget per study: `connect(threads=2, memory="8GB")`**, and one heavy query at a time. The 8-core /
  61 GB host also runs the production stack, a chain backfill and four other studies. Never exceed it.
- Caches go to `research/<study>/cache/` (gitignored). Keep them under ~20 GB per study; delete scratch at the end.
- **Do not touch** the production database container (`polyscanner-postgres`), `django/`, `docker-compose.yml`, the
  running containers, or other studies' folders. The parquet files are read-only.
- The network's DNS filter blocks `*.polymarket.com`. **Do not attempt to circumvent it** (no DoH, no IP pinning, no
  proxies). Other public data sources (e.g. `data.binance.vision` for crypto prices) are fine.
- Code follows the house style: load the `house-comments` skill before writing code (banner per
  function, blank-line rhythm, STEP narration, no docstrings).

## Data — use `research/common/research_common.py`, never re-derive

```python
import sys; sys.path.insert(0, "/research/common")
from research_common import connect, CUTOVER_BLOCK, CUTOVER_EPOCH
con = connect(threads=2, memory="8GB", temp="/research/<study>/cache/tmp")
```

Views:

| view | rows | what |
|---|---|---|
| `markets_v` | 1.02M | one row per market: `condition_id, market_id, event_id, question, slug, event_title, neg_risk, created_at, end_date, token1/2, answer1/2, win1` (1.0 token1 won, 0.0 token2 won, NULL unresolved), `resolved`, `category`, `updown_horizon` |
| `trades_v` | ~1.1B | the clean tape, **2022-11-21 → 2026-04-28 11:50 UTC** |
| `wallet_market` | ~? | cached per (wallet, market) aggregate: `n_trades, n_maker, usd_vol, usd_maker, usd_buy, usd_sell, cash, tok1, usd_long1, usd_short1, first_epoch, last_epoch, vwap_long1, vwap_short1` |

`trades_v` columns: `ts, epoch, block, tx, log_index, address, role, direction, usd, tok, price, condition_id,
market_id, event_id, side` (token1/token2), plus normalized `p1` (token1-equivalent price), `long1` (+1 = long token1,
i.e. BUY token1 or SELL token2), and the PnL legs `cash`, `tok1`.

### Semantics you MUST respect (verified against the blockchain)

1. **One row per on-chain `OrderFilled` event.** `address` = the order signer (a user's proxy wallet).
   `role = 'taker'` iff the event's taker was the exchange contract → that row is the taker order's aggregate
   fill. A match = k maker rows + 1 taker row. **Market-level volume / price series: use `role = 'maker'` rows
   only** (each is one maker fill at the maker's limit price). **Wallet-level accounting: use all of the wallet's rows**
   (each row is exactly that wallet's own fill; nothing is double counted per wallet).
2. `usd`/`tok` are rounded to 2 decimals; `price` is exact. USDC and outcome tokens both have 6 decimals.
3. **PnL (exact, token1-equivalent):** `pnl = sum(cash) + win1 * sum(tok1)` for a resolved market;
   mark-to-market at price p: `sum(cash) + p * sum(tok1)`. Splits/merges are value-neutral, so this holds even for
   wallets that short via split-and-sell. Only wallet-to-wallet transfers and neg-risk conversions (not on the tape)
   can bias it. Treat PnL of a single wallet as noisy.
4. **Resolution:** `win1` from exact `['1','0']` / `['0','1']` outcome vectors (~800k markets). `['0.5','0.5']` and
   near-0/1 vectors (`0.0005/0.9995`) are **excluded** (unresolved or cancelled at snapshot time). The resolution
   timestamp is not in the data — `end_date` is the scheduled end; a market's last trade time is an observable
   proxy for when trading stopped.
5. **The cutover.** Polymarket switched exchange contracts at block ≈86,128,650 (2026-04-28 11:57 UTC); the tape
   after that is defective (it has no SELL fills at all from the V2 switch on) and is **excluded** by `trades_v`.
   Data after the cutover will come from the production chain pipeline later — not your concern.
6. Categories (`markets_v.category`): `sports, crypto_updown, crypto_other, weather, politics, culture, economics,
   other`. `crypto_updown` = the short-horizon "X Up or Down" markets (`updown_horizon`: 5m, 15m, 1h, 4h…) —
   they dominate 2026 volume; analyze them **separately** from everything else, never pooled.
7. Fees: V1 exchanges were fee-free for most markets, but some 2025–26 markets (short crypto) charged taker fees.
   The tape carries no fee column — assume **taker cost ≥ 1–2% of notional** in any strategy backtest, and report
   sensitivity to costs.
8. Volume has exploded: 2026-03 alone has 318M rows; 2023 months have ~20–40k. Weight time periods consciously.

## Methodology standards (non-negotiable)

- **No lookahead.** Any score used at decision time t may only use information observable before t (trades before
  t, resolutions of markets that resolved before t — use the market's last trade time as its resolution-time proxy).
- **Out-of-sample.** Walk-forward or strict train/test splits in time. Report in-sample and out-of-sample separately.
- **Uncertainty.** Outcomes within a market (and within an event) are correlated — use market- or event-clustered
  standard errors or a bootstrap over markets. Report effect sizes with confidence intervals, not just p-values.
- **Multiple testing.** If you scan many variants, say how many and hold out a final test period you touched once.
- **Costs.** Strategy returns must include spread/fee assumptions and show sensitivity.
- **Survivorship / selection.** Wallets that stop trading, markets never resolved, category drift over time.
- Be honest: "no edge found" with good evidence is a valuable result. Do not oversell.

## Deliverables (per study, in `research/<study>/`)

1. `FINDINGS.md` —
   - **Executive summary** (≤10 bullets, the numbers that matter, with CIs),
   - methods, results tables, robustness checks, limitations,
   - **Production spec**: exact definitions of every score/signal/rule worth productionizing, written against the
     production `trades` table (same columns as `trades_v`'s source: `time, block_number, tx_hash, log_index,
     address, role, direction, usd_amount, token_amount, price, condition_id, nonusdc_side, market_id, event_id`) and
     `polyscanner_marketresolution` (`payout_numerators`, `winning_index`) — windows, thresholds, parameters, refresh
     cadence, and what to expose via API.
2. The scripts that produced every number (house style), rerunnable end to end.
3. `results/*.csv` — the small tables behind the findings (for charts), < 50 MB total.

Finish with a short summary message to the orchestrator: headline results, confidence, and file paths.
