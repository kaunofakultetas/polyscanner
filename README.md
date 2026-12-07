# Polyscanner

A production Polymarket analysis platform: the complete on-chain trade history of Polymarket (2022-11 → now, ~2B
fills), kept current in realtime from Polygon, with wallet-level analytics and research-backed signals, served by a
headless JSON API.

- **History** — the downloaded trade tape (1.23B rows) and market catalog (1.02M markets), verified row-by-row against
  the blockchain.
- **Realtime** — every `OrderFilled` event of Polymarket's exchange contracts, decoded from Polygon ~100 s behind the
  chain head, exactly once.
- **Analytics** — per wallet × market ledgers, per-wallet results and archetypes, hourly candles, reconciliation checks.
- **Research** — reproducible studies of market calibration, trader skill, informed flow and short-horizon crypto
  markets (`research/`).

Data provenance: the historical tape and catalog come from the public
[SII-WANGZJ/Polymarket_data](https://huggingface.co/datasets/SII-WANGZJ/Polymarket_data) dataset
([code](https://github.com/SII-WANGZJ/Polymarket_data)), downloaded to `_DOWNLOAD/`.

## Architecture

```mermaid
flowchart LR
    subgraph internet
        RPC[(Polygon RPC<br/>drpc / Alchemy)]
        BIN[(Binance market data<br/>websockets + REST)]
    end
    subgraph external network
        EP[polyscanner-endpoint<br/>Caddy ingress :80]
        EXIT[polyscanner-exit<br/>caddy-l4 SNI allowlist]
    end
    subgraph isolated network - no internet
        VITE[polyscanner-vite<br/>GUI]
        DJ[polyscanner-django<br/>JSON API + job runner<br/>+ the daemons' processes]
        PG[(TimescaleDB<br/>catalog + trades hypertable<br/>+ analytics + ops)]
        DBG[polyscanner-dbgate<br/>read-only SQL UI]
    end
    CRON[polyscanner-cron<br/>busybox crond, no network]
    DAEMONS[polyscanner-live · -reference<br/>· -backfill · -backfill-discovery<br/>docker CLI, no network]
    EP -->|/*| VITE
    EP -->|/django/*| DJ
    EP -->|/dbgate/*| DBG
    DJ -->|pinned via extra_hosts| EXIT --> RPC & BIN
    CRON -. docker exec run_job .-> DJ
    DAEMONS -. docker exec -i run_service .-> DJ
    DJ & DBG --> PG
```

One docker-compose stack in the KNF house layout: all ingress through `polyscanner-endpoint`, all egress through
`polyscanner-exit` (an SNI allowlist — only the Polygon RPC hosts and Binance's public market-data hosts are
reachable), everything else on the internal
`isolated` network. The host runs docker only; every build, test and tool runs in containers.

| service | role |
|---|---|
| `polyscanner-endpoint` | Caddy ingress: `/*` → GUI, `/django/*` → API, `/dbgate/*` → dbgate (own login) |
| `polyscanner-exit` | egress SNI allowlist (`exit/Caddyfile`) |
| `polyscanner-vite` | the GUI (React SPA, built static, served by Caddy) |
| `polyscanner-django` | the headless Django JSON API; also where cron's jobs and the four daemons below execute |
| `polyscanner-live` | the realtime tail daemon (`manage.py ingest_live --loop`, every 15 s) |
| `polyscanner-reference` | the Binance reference-price daemon (`manage.py ingest_reference --loop`): per-second prices of the crypto up/down assets |
| `polyscanner-backfill`, `polyscanner-backfill-discovery` | long-running V2-era chain rebuild (`manage.py backfill`) |
| `polyscanner-cron` | busybox crond: every scheduled job (`run_job <name>`), plus the dispatcher of GUI "run now" requests |
| `polyscanner-postgres` | TimescaleDB 2.30 / PostgreSQL 18 |
| `polyscanner-dbgate` | browser SQL client as the read-only role `polyscanner_ro` |

The four daemons are docker CLI containers like cron: each runs its command inside `polyscanner-django` through
`manage.py run_service`, so one image, one environment and one egress host list serve them all. Each keeps its exec's
stdin open, and `run_service` stops the command (SIGTERM: it finishes the step in flight) when that stream ends — so
`docker stop` / `docker restart polyscanner-live` act on the daemon as they would on its own container. When
`polyscanner-django` restarts, the daemons die with it and come back by their restart policy.

`polyscanner-django` starts its server only once PostgreSQL accepts connections (`manage.py wait_for_db`, the first
step of the image's start command). After a reboot Docker starts every container at once while PostgreSQL may still be
replaying its log, and a dev server started against that never serves: it stays up without listening.

No broker, no task queue: jobs are management commands registered in `django/ops/jobs.py` (the crontab is generated
from it), every run is recorded in `ops_jobrun`, and the GUI can enable/disable a job or queue a run.

## Data model

| table | what |
|---|---|
| `trades` (hypertable, 7-day chunks, market-ordered columnstore — see Storage) | one row per on-chain `OrderFilled` event |
| `polyscanner_market`, `_markettoken`, `_event` | catalog: markets (`source` gamma/chain), token id → market + outcome |
| `polyscanner_tokenalias` | a second token id of a market's outcome: the V3 positions of a CTF market moved over to V3 |
| `polyscanner_v3condition` | what the chain has said about each condition of the 2026 contract generation (V3) — a binary market, a question of a group, a parlay — fact by fact; the catalog is written from it |
| `polyscanner_marketresolution` | payout vectors (`catalog` from the tape snapshot, `chain` from `ConditionResolution`) |
| `polyscanner_scansegment` | ingestion ledger: resumable block ranges per stream (+ the live tails) |
| `polyscanner_ingestioncheck` | reconciliation runs (chain re-fetched and diffed against `trades`) |
| `polyscanner_systemstate` | pause switches and daemon heartbeats |
| `ops_systemuser`, `ops_jobconfig`, `ops_jobrun`, `ops_auditlog` | GUI accounts, job switches and run history, the audit log |
| `analytics_walletmarket` | per wallet × market ledger (cash net of chain fees, token legs, entry VWAP sums) — exactly-once |
| `analytics_ledgerfix` | fee corrections owed to ledger rows and not applied yet (the fee cutover's); readers add them, `net_ledger_fees` drains them |
| `analytics_marketstats` | per market volume, first/last trade, last price, category — exactly-once |
| `analytics_walletstats` | per wallet results, behavior, skill score and tier (research/skill: cluster-robust ROI t-statistic, ≥ 20 clusters, percentile tiers; crypto up/down scored apart), informed score (research/traders: t-statistic across markets of the +1h taker markout, ≥ 20 fills over ≥ 5 markets; top decile = `informed`), archetype (research/traders' rule cascade) — rebuilt nightly |
| `analytics_walletmarkout`, `_walletinformed`, `_markoutchunk` | the informed score's inputs: +1h taker markout sums per wallet × still-open market, the moments of its closed markets, and the ledger of trades chunks folded — each final chunk folded exactly once (`refresh_markouts`, hourly) |
| `analytics_marketsignal` | the smart-money scanner: skilled wallets' positions and 24 h flow in every live, unresolved market — rebuilt hourly |
| `market_candles_1h` (continuous aggregate) | hourly token1-equivalent OHLC / VWAP / volume per market |
| `updown_account` | the crypto up/down series registry: ERC-4337 creator account → asset, horizon, label evidence (56 research accounts seeded; unknown creators added unlabelled, labelled by `learn_updown_accounts`) |
| `updown_window` | one row per crypto up/down market — the crypto resolver's, and the V3 coin windows (`method = v3_request`): asset, horizon, [start, end) window, method + confidence, ambiguous start, creator, creation block/time |
| `reference_kline_1s` (hypertable, 1-day chunks, compressed after 2 days, kept 180 days) | Binance 1 s bars of BTC ETH SOL XRP DOGE BNB ZEC (spot) and HYPE (USD-M perpetual) — ≈10 MB/day compressed |
| `reference_kline_1m` (continuous aggregate) | the 1-minute view of the 1 s bars the fair value's σ reads |
| `updown_checkpoint` | the blend's panel: research checkpoints of resolved up/down windows (fair value, fresh market price, outcome), trailing 45 days |
| `updown_blend` | every nightly fit of the market + fair-value blend, its held-out scores and whether it was adopted (served) |
| `updown_efficiency` | the P5 efficiency monitor per day × asset × horizon: absorption of fair-value jumps, pick-offs, mispriced taker share |
| `analytics_feerate` | the taker fee schedule as charged on chain: fee per $ by category × direction × price decile over the trailing week (V2 events carry the fee) — rebuilt nightly |

### Trade semantics (verified against the chain)

One row per `OrderFilled` event. The wallet (`wallet_id`) is the **order signer**; `role = 'taker'` iff the event's taker is the
exchange contract (the taker order's aggregate record), else `'maker'`; a match is k maker rows + 1 taker row, so
**market volume counts one role** (maker rows) while **wallet accounting uses all of a wallet's rows**. `nonusdc_side`
names the outcome token traded (`token1` = answer 1, usually Yes/Up). PnL is exact in token1-equivalent terms:
`pnl = cash + win1 · tok1` (see `research/README.md`).

Fees: the V2 exchanges charge a chain fill's fee in USDC in both directions — on top of a BUY, out of a SELL's
proceeds (checked on transaction receipts); the V1 ones took a BUY's fee out of the tokens received. The ledger's
cash is **net** of fees (`analytics/deltas.py`, `fee_legs`) since the fee cutover of 2026-09-29. The fees folded gross
before it ($58.8M on 122.4M chain fills) wait in `analytics_ledgerfix`, which every ledger reader adds
(`deltas.LEDGER_SQL`, the positions API) until `net_ledger_fees` drains them into the ledger — so every read is net.
The tape has no fees, so PnL before the V2 switch is gross.

History before block **86,128,600** (the V1 → V2 exchange switch, 2026-04-28 11:57 UTC) is the downloaded tape
(`source` NULL; amounts rounded to 2 decimals). The tape has **no V2 sell fills at all**, so everything from the
switch on is decoded from chain (`source = 1`, exact amounts, plus `token_id`, `counterparty`, `fee`, `exchange`).

### The 2026 contract generation (V3)

Since 2026-05-26 Polymarket has a third exchange (`0xe33337…`) with outcome tokens, condition contracts and an oracle
of its own, none of it on the Gnosis CTF. Parlays and groups of questions trade there since June 2026, binary markets
since 2026-11-23, and every crypto Up/Down market since 2026-12-01 19:00 UTC. The exchange emits the V2 `OrderFilled`
unchanged and charges its fee the same way, so a V3 fill is a `trades` row like any other (`exchange = 5`); what
differs is where its market comes from (`polyscanner/ingest/discovery_v3.py`, addresses and event names in
`contracts.py`):

| market | how the catalog learns it |
|---|---|
| price market ("Up or Down" on a feed) | the oracle's `RequestInitialized`, and the feed, window length and window start from the **input of the creation transaction** (`initializeRequest`) — no event carries them; resolution brings the two prices |
| question market | the same request, with title, description, outcome labels and Gamma id from the optimistic oracle's JSON |
| question of a group (a match's "home / draw / away", an exact score) | its own text from the optimistic oracle, which names its condition; a group has one request and a market per question, all under one untitled `polyscanner_event` keyed by the request id, marked `neg_risk` |
| CTF market moved over (binary, or a neg-risk question) | `MigrationConditionRegistered` pairs its V3 id with its CTF condition; the market keeps its row and gets two `polyscanner_tokenalias` rows |
| parlay | **no market yet**: `CombinatorialConditionPrepared` names the positions it is made of, kept as `legs` on its `polyscanner_v3condition` row; its fills are stored unattributed |

A V3 token id is not a hash: kind byte (1 a binary market, 2 a group's question, 3 a parlay), 16-byte key, for a group
the count of its questions and the question's index, outcome index (`v3_ids.py`). A market made in V3 is kept under
its V3 condition id written at the width of a CTF one, so every reader of `condition_id` takes it unchanged. Its
facts arrive in different blocks and the history is read in no order, so each lands on its `polyscanner_v3condition`
row first and the catalog is written from the row. Price markets are categorized by their feed: `crypto_updown` for
a coin's feed, `economics` for gold, silver, oil and gas; a group's questions by their words, like any question.

A parlay is put together from positions of the other two kinds and is answered by nobody: its "Yes" pays the product
of what its legs paid and its "No" the rest, so it is decided the moment one leg loses. About 14,700 are made a day
(2026-12), most traded once.

The live tails read V3 like everything else. Its **history** has two backfill-only streams, `discovery_v3` and
`fills_v3` (`plan_v3_history`, then the `backfill_v3` job). `trades` has no key that would refuse a fill read
twice, so the two fills streams meet at one block and never overlap: the live tail reads the V3 exchange from the
block after the last planned `fills_v3` segment — planning the history is the handover.

When discovery learns to read more of V3, `plan_v3_history --reread` puts the `discovery_v3` segments back at their
start (and plans the blocks read live since); the stream changes nothing where it finds what it would write, so the
second reading only adds. The groups and the parlays came that way on 2026-12-04.

Not followed yet: the parlays as markets (`check_references` counts their fills in a note), and the V3 exchange's
fills before 2026-11-26.

### Storage

A fill is stored compactly (migrations `0020` to `0022`, November 2026): the transaction hash as its 32 bytes
(`tx`), the signer and the counterparty as `polyscanner_wallet` ids (`wallet_id`, `counterparty_id`), and the three
amounts as integer micro-units (`usd_micro`, `token_micro`, `fee_micro`). `tx_hash`, `usd_amount`, `token_amount` and
`fee` are virtual columns over those, so queries select and filter by the old names and get the old values; a query
that needs an address joins the wallet registry. `price` is stored as it is: the tape rounded its prices separately
from its amounts, so they cannot be recomputed. The history was copied into this layout one weekly chunk at a time
beside the running system, each chunk proven against the old table before it was committed, and the names were swapped
on 2026-11-13: 2.17 billion rows went from 157 GB (hash and addresses as text, amounts as floats) to 102 GB.

Compressed `trades` chunks have no segmentby and are ordered by `(condition_id, time)`, with bloom filters on
`wallet_id` and `token_id`. Measured on 2M real V2 fills, this ordering is 4.1× smaller than raw (wallet-segmented:
1.6×; ordered by wallet: 2.2×), because a market's fills and a transaction's matched orders sit together in one batch.
A market's batches are an index range of the compressed chunk. A wallet's history is read market by market: its
`analytics_walletmarket` rows list the markets it traded and when, and each market is one index probe
(`analytics/api/trades.py`). The `token_id` filter serves the repair of late attributions, which patches a compressed
week one token at a time: it reads the few batches holding the token (0.85 s on a production week, 24 s without).

While the V2 backfill runs, the regular compression policy is paused, since it would compress chunks the workers are
still writing. The hourly `compress_backfilled` job compresses every chunk ending a day before the lowest unfinished
backfill block. Once the backfill is done, the job resumes the policy on its own. It then rebuilds the history
(still in the old address-segmented layout, 2.65×) into the current layout, oldest chunk first, within 50 minutes
per run.

## Ingestion guarantees

- **Exactly once.** Each 100-block step commits its rows together with the segment cursor, behind a
  compare-and-swap on `next_block` (`polyscanner/ingest/segments.py`). Crashes, retries, lease races and restarts can
  neither lose nor duplicate a fill. The analytics aggregates are updated **inside the same transaction** by a
  hook (`analytics/deltas.py`), so they inherit the guarantee.
- **Attributed at write time.** Backfilled fills never run ahead of market discovery (the discovery frontier);
  live fills of not-yet-known markets are patched by `attribute_pending` within minutes.
- **Finality, not a margin.** The live tail writes only blocks the chain has finalized: Polygon's deterministic
  finality puts them 3–4 blocks (~5 s) behind the head. With a 5 s tick, live fills are ~10 s behind real time, which
  is what the crypto up/down fair value needs. Only if the RPC cannot name the finalized block does it fall back to
  head − `SCANNER_CONFIRMATIONS` (50 blocks, ~100 s).
- **Proven, continuously.** `verify_ingestion` (daily, and on demand) re-fetches random processed windows from the
  RPC and diffs them against `trades` event by event, plus a ledger-gap check. The first run: 15 windows, 198,841
  events, 0 missing, 0 extra.

## Operations

All commands run from the repo root. `manage.py` commands run inside the django container:
`sudo docker exec polyscanner-django python3 manage.py <command>`.

| task | how |
|---|---|
| deploy / update the stack | `./runUpdateThisStack.sh` (idempotent: secrets, migrations, admin account, read-only role) |
| GUI login | `http://<host>/` — `POLYSCANNER_ADMIN_EMAIL` / `POLYSCANNER_ADMIN_PASSWORD` from `.env` |
| jobs | GUI → Sistema, or `manage.py run_job <name>`; after editing `django/ops/jobs.py`: `manage.py print_crontab > cron/crontab` and rebuild `polyscanner-cron` |
| ingestion status | `manage.py ingest_status` — lag per stream, backfill progress, discovery frontier, compression |
| reconcile against chain | `manage.py verify_ingestion --windows 20` (non-zero exit on failure) |
| **switch to Alchemy** | in `.env`: `POLYGON_RPC_URLS=https://polygon-mainnet.g.alchemy.com/v2/<KEY>,https://polygon.drpc.org` and `SCANNER_CHUNK_SIZE=2000`; then `./runUpdateThisStack.sh`. Raise `--workers` in the backfill service if the plan allows |
| on-chain market discovery | enabled (`DISCOVERY_ENABLED=True` in `.env`); its backfill is the `polyscanner-backfill-discovery` service |
| plan the V2-era rebuild (one-time, done) | `manage.py prepare_chain_backfill` — pins live tails, plans segments, pauses compression, clears defective tape rows |
| read the V3 history | `manage.py plan_v3_history` — plans the two history streams and hands the V3 exchange's fills to the live tail (a lower `--fills-from` later extends the fills history downward); then the `backfill_v3` job reads what is planned |
| after the fills backfill completes | nothing for compression (`compress_backfilled` resumes the policy, then relayouts the history); run `manage.py refresh_candles --since 2026-04-28` |
| after the discovery backfill completes (done 2026-09-29: 0 to patch) | `manage.py attribute_pending --days 30` once — the cron job looks back 7 days only (the compression age), which covers live fills of markets discovery found late. The chain fills still unattributed (~22k since the V2 switch, 0.02%) trade tokens no discovered market names |
| fee cutover (one-time, 2026-09-29 — done up to the overlay) | `manage.py net_ledger_fees` — nets the chain fees the ledger had folded gross, exactly once: final sum without a lock, a seconds-long cutover under the `ledger_net_fees` flag, the rest summed, then all of it into `analytics_ledgerfix` in one transaction (readers are net from there). Left to do: drain it into the ledger when the disk is idle (after the backfill) — rerun the command (resumable; random-IO bound, ~400 rows/s, ~1.5 days) |
| informed score | `refresh_markouts` (hourly) folds each final trades week into the markout sums (the history's first pass takes about a day of runs); `rebuild_wallet_stats` turns them into `informed_score` / `informed_score_ud` nightly |
| analytics bootstrap (one-time, done) | throwaway container on the isolated network — see the header of `analytics/management/commands/bootstrap_analytics.py` |
| candle history | `manage.py refresh_candles --since 2022-11-01` |
| backups | nightly `backup_config` → `_DATA/backups/config-<date>.json.gz` (14 kept): accounts, job switches and history, audit log, ingestion ledger, pause switches, calibration fits, the up/down registry. Restore: `manage.py loaddata <file>`. Everything else is rebuilt from its source (trades: backfill + `import_trades`; aggregates: `bootstrap_analytics`; stats and scanner: their jobs) |
| tests | `django/runTests.sh` (throwaway TimescaleDB; never touches the running stack) |
| crypto up/down | `identify_updown` (every 5 min) maps new resolver markets and drains the V2 backlog newest first; `learn_updown_accounts` (hourly) labels unknown creators; monitors at `GET /django/api/updown/health` — see below |
| inspect data | `http://<host>/dbgate/` — login `dbgate` / `DBGATE_PASSWORD` from `.env`, read-only role |

### Network constraints

The hosting network's DNS filter (Cisco Umbrella / OpenDNS) blocks `*.polymarket.com`, so Polymarket's Gamma, CLOB and
data APIs are unreachable. The platform does **not** work around the filter; instead, everything comes from the
public blockchain: fills from the exchange contracts, new markets, question text and resolutions from the
ConditionalTokens contract and the oracle adapters (`polyscanner/ingest/discovery.py`). The Gamma sync
(`sync_markets`) is kept, disabled, for when egress is allowed — add its host to `exit/Caddyfile` then.

### Crypto up/down live fair value

The crypto resolver's 5m / 15m / 4h "Up or Down" markets carry no text on chain. `identify_updown` reads each
new market's creation transaction (one `eth_getLogs` over CTF `ConditionPreparation` + EntryPoint
`UserOperationEvent` per cluster of blocks, ≤ 2 requests/s): the userOp sender is the series account, the window
is `H·round((block_ts + LEAD_S)/H)` (research/updown_identify §7; `LEAD_S` = 86,033 s since September 2026 — it
follows the account generations, see `django/updown/identify.py`). The 4h and the daily series follow New York's
clock instead of the epoch — every fourth hour of the New York day, and noon to noon — so their grid moves by an
hour in UTC at a DST switch (`identify.grid_floor`; the 4h rule was missing until 2026-12-03, and the old
resolver's 4h windows of 2026-11-01 → 12-03 were stored an hour early and flagged until then). A start flagged as
uncertain (burst, clash, gap) is served without a fair value and settled from the market's resolution time once
it resolves.
The series moved to the 2026 contract generation — BNB, DOGE, HYPE, SOL and XRP on 2026-11-23, BTC, ETH and ZEC on
2026-12-01 19:00 UTC (see "The 2026 contract generation" above). A V3 window needs no identifying — its
request names the feed, the length and the start — so `identify_updown` first gives every V3 coin window its row
straight from `polyscanner_v3condition` (`method = v3_request`, never ambiguous). Only the windows from 2026-11-23
on get one (`windows.ADOPT_V3_FLOOR`): the V3 contracts prepared windows long before — ZEC from 2026-09-22, five
more coins from 11-06 to 11-20 — while those coins still traded on the old exchange, and a row for one of them
would hide the old window that carried the trading. The old resolver still prepares
and resolves a market for every slot, which nobody trades: where a V3 window stands for the same asset, horizon and
start, the old one is left out of the live page, the efficiency day, the blend panel and the health report's proxy
and resolution checks (`identify.NOT_SHADOWED_SQL`) — a slot counts once. A V3 window enters the panel and an
efficiency day only from where the V3 exchange's fills are complete (`blend.v3_fills_ingested_from`): an efficiency
day with a V3 window from before that stays "not ready". The health report counts a V3 window as identified and
alerts on a V3 coin request that got no row (a coin without a reference feed, a length that is no horizon).
`polyscanner-reference` streams Binance: spot
1 s klines (`data-stream.binance.vision`, gaps repaired from `data-api.binance.vision`) and, since HYPE has no
spot pair, the USD-M HYPEUSDT perpetual's 1 m kline stream (`fstream.binance.com/market/…`) sampled per second
— perpetual prices, and no REST repair for them (the futures REST host is not allowlisted). `GET
/django/api/updown/live` prices every active window with research/crypto_updown P3
(`FV = Φ(ln(S_t/S_open)/√(k²σ²(settle−t)+s²))`, tail-floored) next to the market's last on-chain maker price.
Chain fills arrive ~100 s behind the head, so the market side is never fresher than that. The boundary timing
and the 5m / 15m parameters were re-validated on September 2026 production windows (header of
`django/updown/fairvalue.py`): the resolving feed samples ~30 s before the nominal boundaries (5m −35 s, 15m
−29 s). A V3 window is priced off what its feed reports — a 60-second average: open and settle are the mean of
the 60 one-second closes ending 4 s before the boundary, the fair value counts the seconds of the settle average
that have already passed, and the parameters are the V3 feeds' own (validated 2026-12-04 on the V3 windows since
the move, same header: the sample names the outcome of 99.2% of the held-out 5m windows against 94.7% for the
old resolver's sample). `manage.py ingest_reference --history <ISO time>` (UTC unless it carries an offset) back-fills the spot
1 s history a refit needs. The
nightly `refit_updown_blend` fits the research's blend `logit(P) = b0 + b_m·logit(p_mkt) + b_f·logit(FV_cal)`
per horizon × phase and serves it as `p_blend` only while it beats both the market and the fair value on held-out
days (the rule is in the header of `django/updown/blend.py`); `refresh_updown_efficiency` computes the P5
monitor (`GET /django/api/updown/efficiency`) — the missing days by itself, and with `--since <day>` (also a
parameter of the manual job) every day from that one on again, for when their windows or fills changed after the
rows were made; a day that is not ready keeps its rows.

### RPC limits

drpc's free tier caps `eth_getLogs` at ~100 blocks per call; at head volume (~100 fills per block) a call returns
~14k logs / 13 MB. The V2-era rebuild is ~8.4M blocks (≈1B fills) — about a day on the free tier with the host
otherwise idle, a few hours with an Alchemy key.

## Repository

```
docker-compose.yml        the whole stack
runUpdateThisStack.sh     idempotent deploy
endpoint/Caddyfile        ingress routes
exit/Caddyfile            egress allowlist
django/                   config/ (settings, urls), polyscanner/ (catalog, trades, ingestion),
                          analytics/ (aggregates, candles, wallet stats, scores), ops/ (jobs, control),
                          updown/ (crypto up/down window map, Binance feed, fair value), runTests.sh
research/                 shared brief, common DuckDB views, one folder per study
swagger/swagger.yaml      OpenAPI spec of the JSON API
_DOWNLOAD/                the parquet tape and catalog (read-only input)
_DATA/                    runtime: database, DuckDB spill
```
