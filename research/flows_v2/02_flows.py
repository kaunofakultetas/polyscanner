############################################################
#  [*] 02_flows — transfer legs → per-event money flows
#
#  01_fetch keeps every leg of each deposit, withdrawal and
#  peer transaction and the wallet legs of the other USDC
#  transactions. This step reads them one COMPLETE shard at
#  a time (its stats file written — a legs file alone, or a
#  .tmp, may still be in progress) and writes per shard
#  cache/events/<kind>_<start>.parquet:
#
#    deposits    one row per pUSD mint of a non-zero amount:
#                the wallet it ends at (a mint to a holder
#                that forwards the pUSD on in the same
#                transaction is followed), the amount, the
#                ROUTE — the address whose USDC.e / USDC went
#                into the pUSD contract for it (= the wallet
#                itself for the classic path: USDC.e sent to
#                the wallet, which wraps it) — and the PAYER:
#                the earliest outside address upstream of the
#                route in the same transaction (NULL when the
#                route already held the money)
#    withdrawals one row per pUSD burn: the WITHDRAWER (the
#                burnt pUSD walked back to the first outside
#                holder: a direct unwrap is holder → pUSD
#                contract → burn; a relayed one passes a relay
#                and a burner first), the amount it sent, the
#                fee legs paid on the way, and the RECIPIENT —
#                where the USDC.e / USDC the reserve released
#                ended up
#    peers       one row per pUSD leg between two outside
#                addresses, `relayed` when its transaction pays
#                the relay-fee collector (the fee leg itself is
#                plumbing, not a row)
#    wallet_usdc one row per USDC.e / USDC leg touching a
#                trading wallet in a transaction with no leg to
#                an exchange or the CTF side (those are V1-era
#                trades and splits, already on the tape): the
#                wallet, its counterparty, the direction
#    txs         per shard and class: transactions, legs,
#                rows, $, and what was dropped
#
#  No event table keeps the transaction hash (it was half of
#  their size): (block, log_index) locates every leg in the
#  shard's legs file for an audit. minted_to is only set when
#  the mint went to a holder other than the wallet.
#
#  What the first shards showed (FINDINGS §1), and why:
#
#    - the V2 switch's migration is the wallets wrapping
#      their own USDC.e (route = wallet) — ~32k in the first
#      hour, then the classic deposit path at 5–10k an hour
#    - four vanity-address routes mint ZERO pUSD to hundreds
#      of thousands of wallets (an activation, not money):
#      zero-amount mints are dropped
#    - from June a vanity-address minter mints pUSD with no
#      USDC wrap in the transaction and passes it on to the
#      wallet (a bridge / on-ramp: the money comes from off
#      this chain): route NULL, minted_to = the minter
#    - withdrawals in April–May are direct unwraps; tens of
#      thousands are dust (cents) swept to one collector
#    - the most frequent peer transfer is a wallet paying a
#      few $ to a trading wallet (one that has traded before,
#      never one being funded) plus a ~2% leg to the relay-
#      fee collector: thousands of receivers have > 100
#      payers, 3.5–7% of payer → receiver pairs ever pay
#      back, ~0.005% are same-minute siblings — payments to
#      services, kept but flagged `relayed` (04 never links
#      on them)
#
#    python3 /research/flows_v2/02_flows.py
#
#  Incremental: shards whose five outputs exist are skipped,
#  so rerunning picks up what the fetch has added since.
############################################################


import glob
import os

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from flows_common import (
    study_connect, log, save, CACHE, EVENTS_DIR, EVENT_KINDS, EXCHANGES, CTF_SIDE, INFRA, PUSD_CONTRACT, RESERVE,
    FEE_COLLECTOR, WALLETS_PATH, PUSD, ZERO,
)

LEGS_DIR = f"{CACHE}/flows"
STATS_DIR = f"{CACHE}/flows_stats"

# a USDC leg next to one of these is a V1-era trade or a
# split / merge, not a money flow
TRADE_SIDE = EXCHANGES | CTF_SIDE

SCHEMAS = {
    "deposits": pa.schema([
        ("block", pa.int64()), ("ts", pa.int64()), ("log_index", pa.int32()),
        ("wallet", pa.string()), ("minted_to", pa.string()), ("amount", pa.float64()), ("route", pa.string()),
        ("token_in", pa.int8()), ("payer", pa.string()), ("hops", pa.int16()), ("n_mints", pa.int16()),
        ("is_wallet", pa.bool_()),
    ]),
    "withdrawals": pa.schema([
        ("block", pa.int64()), ("ts", pa.int64()), ("log_index", pa.int32()),
        ("wallet", pa.string()), ("amount", pa.float64()), ("burned", pa.float64()), ("hops", pa.int16()),
        ("fee", pa.float64()), ("recipient", pa.string()), ("recipient_token", pa.int8()), ("released", pa.float64()),
        ("n_burns", pa.int16()), ("is_wallet", pa.bool_()),
    ]),
    "peers": pa.schema([
        ("block", pa.int64()), ("ts", pa.int64()), ("log_index", pa.int32()),
        ("src", pa.string()), ("dst", pa.string()), ("amount", pa.float64()), ("src_wallet", pa.bool_()),
        ("dst_wallet", pa.bool_()), ("relayed", pa.bool_()), ("relay_fee", pa.float64()), ("n_legs", pa.int16()),
    ]),
    "wallet_usdc": pa.schema([
        ("block", pa.int64()), ("ts", pa.int64()), ("log_index", pa.int32()),
        ("token", pa.int8()), ("wallet", pa.string()), ("cp", pa.string()), ("inflow", pa.bool_()),
        ("amount", pa.float64()), ("cp_wallet", pa.bool_()),
    ]),
    "txs": pa.schema([
        ("start", pa.int64()), ("kind", pa.string()), ("txs", pa.int64()), ("legs", pa.int64()),
        ("events", pa.int64()), ("usd", pa.float64()), ("dropped", pa.int64()), ("unmatched", pa.int64()),
    ]),
}








############################################################
# complete_shards
############################################################
#
# The shard starts 01_fetch has finished (its stats file is
# renamed into place last) that still lack one of this
# step's outputs.
#
# Used by:
#   - main (below)
############################################################

def complete_shards():
    todo = []
    for path in sorted(glob.glob(f"{STATS_DIR}/*.parquet")):
        start = int(os.path.basename(path).split(".")[0])
        if not os.path.exists(f"{LEGS_DIR}/{start:09d}.parquet"):
            continue
        if all(os.path.exists(f"{EVENTS_DIR}/{kind}_{start:09d}.parquet") for kind in EVENT_KINDS):
            continue
        todo.append(start)
    return todo








############################################################
# deposit_sql
############################################################
#
# The deposit rows of the shard in temp table l (header),
# set-based:
#
#   mints   pUSD 0x0 → holder legs of a non-zero amount
#   route   the nearest earlier USDC.e / USDC leg into the
#           pUSD contract (ASOF; batched deposits repeat
#           wrap → mint → reserve, so they pair in log order)
#   wallet  the holder, or — when the holder is not a
#           trading wallet and passes the pUSD on exactly
#           once later in the transaction — that recipient
#   payer   single-mint transactions: the source of the
#           transaction's earliest USDC.e / USDC leg when it
#           precedes the wrap (the start of the chain into
#           the route); batched ones: the source of the
#           nearest earlier leg into the route. Never the
#           route, the wallet, plumbing or the zero address;
#           NULL when the route already held the money
#   hops    the USDC legs before the wrap (single-mint)
#
# Returns (frame, zero-amount mints, mints with no wrap).
#
# Used by:
#   - process_shard (below)
############################################################

def deposit_sql(con, infra):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE mints AS
        SELECT tx, block, block_ts AS ts, log_index AS li, dst AS minted_to, amount
        FROM l WHERE kind = 'deposit' AND token = {PUSD} AND src = '{ZERO}'
    """)
    zero = con.execute("SELECT count(*) FROM mints WHERE amount = 0").fetchone()[0]
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE wraps AS
        SELECT tx, log_index AS li, src AS route, token AS token_in
        FROM l WHERE kind = 'deposit' AND token <> {PUSD} AND dst = '{PUSD_CONTRACT}' AND amount > 0
    """)
    df = con.execute(f"""
        WITH m AS (
            SELECT *, count(*) OVER (PARTITION BY tx) AS n_mints FROM mints WHERE amount > 0
        ), d AS (
            SELECT m.*, w.route, w.token_in, w.li AS wrap_li
            FROM m ASOF LEFT JOIN wraps w ON m.tx = w.tx AND m.li > w.li
        ), fwd AS (
            SELECT d.tx, d.li, any_value(f.dst) AS next_holder, count(*) AS n_fwd
            FROM d JOIN l f ON f.tx = d.tx AND f.kind = 'deposit' AND f.token = {PUSD} AND f.src = d.minted_to
                           AND f.log_index > d.li AND f.dst <> '{ZERO}'
            WHERE d.minted_to NOT IN (SELECT address FROM wal)
            GROUP BY 1, 2
        ), first_leg AS (
            SELECT tx, arg_min(src, log_index) AS src0, min(log_index) AS li0
            FROM l WHERE kind = 'deposit' AND token <> {PUSD} GROUP BY 1
        ), into_route AS (
            SELECT tx, dst AS route, log_index AS li, src FROM l
            WHERE kind = 'deposit' AND token <> {PUSD} AND dst <> '{PUSD_CONTRACT}'
        ), d2 AS (
            SELECT d.*, CASE WHEN f.n_fwd = 1 THEN f.next_holder ELSE d.minted_to END AS wallet
            FROM d LEFT JOIN fwd f USING (tx, li)
        ), d3 AS (
            SELECT d2.*, fl.src0, fl.li0, r.src AS src_into
            FROM d2 LEFT JOIN first_leg fl USING (tx)
            ASOF LEFT JOIN into_route r ON r.tx = d2.tx AND r.route = d2.route AND d2.wrap_li > r.li
        ), pre AS (
            SELECT d.tx, d.li, count(*) AS hops
            FROM d JOIN l x ON x.tx = d.tx AND x.kind = 'deposit' AND x.token <> {PUSD} AND x.log_index < d.wrap_li
            WHERE d.n_mints = 1 GROUP BY 1, 2
        )
        SELECT d3.tx, d3.block, d3.ts, d3.li AS log_index, d3.wallet,
               CASE WHEN d3.minted_to <> d3.wallet THEN d3.minted_to END AS minted_to, d3.amount / 1e6 AS amount,
               d3.route, d3.token_in,
               CASE WHEN d3.route IS NULL OR d3.route = d3.wallet THEN NULL
                    WHEN d3.n_mints = 1 THEN CASE WHEN d3.li0 < d3.wrap_li AND d3.src0 <> d3.route AND d3.src0 <> d3.wallet
                                                       AND d3.src0 NOT IN ({infra}) THEN d3.src0 END
                    ELSE CASE WHEN d3.src_into <> d3.wallet AND d3.src_into NOT IN ({infra}) THEN d3.src_into END
               END AS payer,
               coalesce(pre.hops, 0) AS hops, d3.n_mints, d3.wallet IN (SELECT address FROM wal) AS is_wallet
        FROM d3 LEFT JOIN pre USING (tx, li)
    """).df()
    return df, zero, int(df.route.isna().sum())








############################################################
# withdrawal_sql
############################################################
#
# The withdrawal rows of the shard in temp table l (header),
# set-based: per pUSD burn, the burnt pUSD walked back up to
# three hops (the nearest earlier pUSD leg into the current
# holder, ASOF) — the withdrawer is the first trading
# wallet on the way, else the last holder reached; amount =
# what the withdrawer sent, fee = that minus the burn (a
# relay's cut; 0 for a direct unwrap); the recipient is the
# k-th USDC.e / USDC leg out of the reserve for the k-th
# burn, followed one hop when it lands on a non-wallet that
# passes the same token on exactly once. Returns (frame,
# 0, burns whose walk ended on plumbing).
#
# Used by:
#   - process_shard (below)
############################################################

def withdrawal_sql(con, infra):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE pin AS
        SELECT tx, dst AS holder, log_index AS li, src, amount FROM l
        WHERE kind = 'withdrawal' AND token = {PUSD} AND src <> '{ZERO}'
    """)
    df = con.execute(f"""
        WITH b AS (
            SELECT tx, block, block_ts AS ts, log_index AS li, src AS burner, amount AS burned,
                   row_number() OVER (PARTITION BY tx ORDER BY log_index) AS k, count(*) OVER (PARTITION BY tx) AS n_burns
            FROM l WHERE kind = 'withdrawal' AND token = {PUSD} AND dst = '{ZERO}'
        ), h1 AS (
            SELECT b.*, p.src AS w1, p.li AS li1, p.amount AS a1
            FROM b ASOF LEFT JOIN pin p ON p.tx = b.tx AND p.holder = b.burner AND b.li > p.li
        ), h2 AS (
            SELECT h1.*, p.src AS w2, p.li AS li2, p.amount AS a2
            FROM h1 ASOF LEFT JOIN pin p ON p.tx = h1.tx AND p.holder = h1.w1 AND h1.li1 > p.li
        ), h3 AS (
            SELECT h2.*, p.src AS w3, p.li AS li3, p.amount AS a3
            FROM h2 ASOF LEFT JOIN pin p ON p.tx = h2.tx AND p.holder = h2.w2 AND h2.li2 > p.li
        ), pick AS (
            SELECT h3.*,
                   CASE WHEN w1 IN (SELECT address FROM wal) OR w2 IS NULL THEN 1
                        WHEN w2 IN (SELECT address FROM wal) OR w3 IS NULL THEN 2 ELSE 3 END AS hops
            FROM h3
        ), w AS (
            SELECT *, CASE hops WHEN 1 THEN w1 WHEN 2 THEN w2 ELSE w3 END AS wallet,
                   CASE hops WHEN 1 THEN a1 WHEN 2 THEN a2 ELSE a3 END AS gross,
                   CASE hops WHEN 1 THEN li1 WHEN 2 THEN li2 ELSE li3 END AS wli
            FROM pick
        ), rel AS (
            SELECT tx, log_index AS li, dst, token, amount, row_number() OVER (PARTITION BY tx ORDER BY log_index) AS k
            FROM l WHERE kind = 'withdrawal' AND token <> {PUSD} AND src = '{RESERVE}'
        ), fwd AS (
            SELECT r.tx, r.k, any_value(f.dst) AS next_dst, count(*) AS n_fwd
            FROM rel r JOIN l f ON f.tx = r.tx AND f.kind = 'withdrawal' AND f.token = r.token AND f.src = r.dst
                               AND f.log_index > r.li
            WHERE r.dst NOT IN (SELECT address FROM wal)
            GROUP BY 1, 2
        )
        SELECT w.tx, w.block, w.ts, w.wli AS log_index, w.wallet, w.gross / 1e6 AS amount, w.burned / 1e6 AS burned,
               w.hops, greatest(w.gross - w.burned, 0) / 1e6 AS fee,
               CASE WHEN f.n_fwd = 1 THEN f.next_dst ELSE r.dst END AS recipient, r.token AS recipient_token,
               r.amount / 1e6 AS released, w.n_burns, w.wallet IN (SELECT address FROM wal) AS is_wallet
        FROM w LEFT JOIN rel r USING (tx, k) LEFT JOIN fwd f USING (tx, k)
        WHERE w.wallet IS NOT NULL AND w.wallet NOT IN ({infra})
    """).df()
    n_burns = con.execute(f"SELECT count(*) FROM l WHERE kind = 'withdrawal' AND token = {PUSD} AND dst = '{ZERO}'").fetchone()[0]
    return df, 0, int(n_burns - len(df))








############################################################
# process_shard
############################################################
#
# One complete shard → its five event files (header), each
# written under a .tmp name and renamed. Returns the shard's
# txs rows.
#
# Used by:
#   - main (below)
############################################################

def process_shard(con, start):
    infra = ", ".join(f"'{a}'" for a in sorted(INFRA))
    con.execute(f"CREATE OR REPLACE TEMP TABLE l AS SELECT * FROM read_parquet('{LEGS_DIR}/{start:09d}.parquet')")
    out, counts = {}, {}
    per_kind = con.execute("SELECT kind, count(DISTINCT tx), count(*) FROM l GROUP BY 1").fetchall()
    n = {kind: (txs, legs) for kind, txs, legs in per_kind}


    # STEP 1: deposits and withdrawals
    # ================================
    for kind, fn, name in (("deposit", deposit_sql, "deposits"), ("withdrawal", withdrawal_sql, "withdrawals")):
        df, dropped, unmatched = fn(con, infra)
        out[name] = df
        txs, legs = n.get(kind, (0, 0))
        counts[kind] = [txs, legs, len(df), float(df.amount.sum()), dropped, unmatched]


    # STEP 2: peer legs between outside addresses, relay-fee
    # transactions flagged
    # ======================================================
    out["peers"] = con.execute(f"""
        WITH fee AS (SELECT tx, sum(amount) / 1e6 AS relay_fee FROM l
                     WHERE kind = 'peer' AND token = {PUSD} AND dst = '{FEE_COLLECTOR}' GROUP BY 1),
             nl AS (SELECT tx, count(*) AS n_legs FROM l WHERE kind = 'peer' GROUP BY 1)
        SELECT l.tx, l.block, l.block_ts AS ts, l.log_index, l.src, l.dst, l.amount / 1e6 AS amount,
               l.src IN (SELECT address FROM wal) AS src_wallet, l.dst IN (SELECT address FROM wal) AS dst_wallet,
               fee.tx IS NOT NULL AS relayed, fee.relay_fee, nl.n_legs
        FROM l LEFT JOIN fee USING (tx) LEFT JOIN nl USING (tx)
        WHERE l.kind = 'peer' AND l.token = {PUSD} AND l.src NOT IN ({infra}) AND l.dst NOT IN ({infra})
    """).df()
    txs, legs = n.get("peer", (0, 0))
    counts["peer"] = [txs, legs, len(out["peers"]), float(out["peers"].amount.sum()), legs - len(out["peers"]), 0]


    # STEP 3: wallet USDC legs outside trades and splits
    # ==================================================
    trade = ", ".join(f"'{a}'" for a in sorted(TRADE_SIDE))
    out["wallet_usdc"] = con.execute(f"""
        WITH tr AS (SELECT DISTINCT tx FROM l WHERE kind = 'wallet_usdc' AND (src IN ({trade}) OR dst IN ({trade}))),
             k AS (SELECT l.*, l.dst IN (SELECT address FROM wal) AS inflow FROM l
                   WHERE l.kind = 'wallet_usdc' AND l.tx NOT IN (SELECT tx FROM tr))
        SELECT tx, block, block_ts AS ts, log_index, token, CASE WHEN inflow THEN dst ELSE src END AS wallet,
               CASE WHEN inflow THEN src ELSE dst END AS cp, inflow, amount / 1e6 AS amount,
               (CASE WHEN inflow THEN src ELSE dst END) IN (SELECT address FROM wal) AS cp_wallet
        FROM k
    """).df()
    txs, legs = n.get("wallet_usdc", (0, 0))
    counts["wallet_usdc"] = [txs, legs, len(out["wallet_usdc"]), float(out["wallet_usdc"].amount.sum()),
                             legs - len(out["wallet_usdc"]), 0]


    # STEP 4: write the five files
    # ============================
    out["txs"] = pd.DataFrame([{"start": start, "kind": kind, "txs": c[0], "legs": c[1], "events": c[2], "usd": c[3],
                                "dropped": c[4], "unmatched": c[5]} for kind, c in counts.items()])
    for kind in EVENT_KINDS:
        table = pa.Table.from_pandas(out[kind].reindex(columns=SCHEMAS[kind].names), schema=SCHEMAS[kind],
                                     preserve_index=False)
        path = f"{EVENTS_DIR}/{kind}_{start:09d}.parquet"
        pq.write_table(table, f"{path}.tmp", compression="zstd")
        os.replace(f"{path}.tmp", path)
    con.execute("DROP TABLE l")
    return out["txs"].to_dict("records")








############################################################
# main
############################################################
#
# Every complete, unprocessed shard → its event files; then
# the check of every processed shard against 01_fetch's own
# counts (results/flows_check.csv): transactions per class
# must match exactly (01_fetch counts every USDC-only
# transaction but keeps only their wallet legs, so that
# class matches on legs).
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    os.makedirs(EVENTS_DIR, exist_ok=True)
    con = study_connect()
    con.execute(f"CREATE TEMP TABLE wal AS SELECT address FROM read_parquet('{WALLETS_PATH}')")
    todo = complete_shards()
    log(f"{len(todo)} shard(s) to process")
    for start in todo:
        txs = process_shard(con, start)
        log(f"shard {start:,}: " + ", ".join(f"{r['kind']} {r['txs']:,} txs → {r['events']:,} rows" for r in txs))


    # STEP 1: every processed shard against 01_fetch's counts
    # =======================================================
    stats = pd.concat([pd.read_parquet(p) for p in sorted(glob.glob(f"{STATS_DIR}/*.parquet"))], ignore_index=True)
    mine = pd.concat([pd.read_parquet(p) for p in sorted(glob.glob(f"{EVENTS_DIR}/txs_*.parquet"))], ignore_index=True)
    wide = mine.pivot_table(index="start", columns="kind", values=["txs", "legs", "events", "usd", "dropped",
                                                                  "unmatched"])
    wide.columns = [f"{a}_{b}" for a, b in wide.columns]
    check = stats.merge(wide.reset_index(), on="start", how="inner")
    for kind in ("deposit", "withdrawal", "peer"):
        check[f"txs_match_{kind}"] = check[f"txs_{kind}"] == check[f"tx_{kind}"]
    for kind in ("deposit", "withdrawal", "peer", "wallet_usdc"):
        check[f"legs_match_{kind}"] = check[f"legs_{kind}"] == check[f"rows_{kind}"]
    save(check, "flows_check", echo=False)
    log(f"{len(check)} shard(s) checked; tx counts match 01_fetch on "
        f"{int(check.filter(like='txs_match').all(axis=1).sum())}, leg counts on "
        f"{int(check.filter(like='legs_match').all(axis=1).sum())}")








if __name__ == "__main__":
    main()
