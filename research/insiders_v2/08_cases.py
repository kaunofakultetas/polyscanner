############################################################
#  [*] 08_cases — descriptive case studies of V2 longshot
#  wins by fresh and one-bet wallets
#
#  The famous "insider" stories are big longshot wins by
#  brand-new wallets. This lists the largest of the V2 era
#  (2026-04-28 → the export) and puts them next to the
#  population they come from — every fresh / one-bet
#  longshot position, won or lost. Addresses only; nothing
#  here tries to say who is behind a wallet.
#
#  Unit: a POSITION = one wallet's buys (maker or taker) of
#  one token of one resolved non-updown market in the V2
#  era, with
#
#    stake, vwap  USD spent on the token / USD per token
#    pnl          the wallet's whole PnL in that market at
#                 resolution, net of the fees it paid
#                 (Σcash + payoff1 · Σtok1 − Σfee)
#    fresh        wallet ≤ 7 days old at its first fill in
#                 the market, ≤ 2 markets entered before it
#    one_bet      the wallet's lifetime (V1 + V2, up/down
#                 included) is this one market — EX POST
#    lead_first / lead_last  hours from the first / last buy
#                 to the chain resolution
#    flagged      the pre-registered F1 flag fired on it;
#                 follow_ret = what following it at +30 s
#                 returned net of fees
#
#  The population table gives the win rate per position
#  against the mean position VWAP (what a $1-per-flag
#  follower faces) and, separately, stake-weighted (what
#  the bettors as a group won): a few huge winning stakes
#  make the two very different.
#
#  Run after 07_test.py: the positions include the test
#  months, so they are read only once the test is done.
#
#    results/cases_top.csv, results/cases_population.csv
#
#    python3 /research/insiders_v2/08_cases.py
############################################################


import pandas as pd

from insiders_common import (
    study_connect, log, save, derive, rule_mask, follow_frame, load_fees, tape_path, CACHE, MARKETS_PATH,
    WALLETS_PATH, FIRSTS_PATH, CUTOVER_EPOCH,
)

ADDRESSES_V1 = f"{CACHE}/addresses_v1.parquet"
LONGSHOT_Q = 0.2
MIN_STAKE = 1000
TOP_N = 50








############################################################
# positions
############################################################
#
# Every V2-era position (header) of a resolved non-updown
# market with ≥ $MIN_STAKE on a token bought at VWAP ≤
# LONGSHOT_Q, with wallet facts → temp table pos.
#
# Used by:
#   - main (below)
############################################################

def positions(con):
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE wm AS
        SELECT wid, mid,
               sum(CASE WHEN is_tok1(flags) THEN CASE WHEN is_buy(flags) THEN -usd ELSE usd END
                        ELSE CASE WHEN is_buy(flags) THEN tok - usd ELSE usd - tok END END) AS cash,
               sum(long1(flags) * tok) AS tok1, sum(fee) AS fee, min(epoch) AS first_epoch
        FROM read_parquet('{tape_path("v2")}')
        GROUP BY 1, 2
    """)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE pos AS
        WITH b AS (
            SELECT wid, mid, long1(flags) AS s, sum(usd) AS stake, sum(tok) AS tokens, min(epoch) AS first_buy,
                   max(epoch) AS last_buy, count(*) AS n_buys
            FROM read_parquet('{tape_path("v2")}')
            WHERE is_buy(flags)
            GROUP BY 1, 2, 3
            HAVING sum(usd) >= {MIN_STAKE} AND sum(usd) <= {LONGSHOT_Q} * sum(tok)
        )
        SELECT b.*, b.stake / b.tokens AS vwap, m.question, m.category, m.res_epoch,
               wm.first_epoch - w.first_epoch <= 7 * 86400 AND coalesce(f.k + 1, 0) <= 2 AS fresh,
               CASE WHEN b.s = 1 THEN m.payoff1 ELSE 1 - m.payoff1 END AS payoff,
               wm.cash + m.payoff1 * wm.tok1 - wm.fee AS pnl, wm.first_epoch AS m_first,
               wm.first_epoch - w.first_epoch AS age, w.n_markets_eras AS n_markets_life,
               coalesce(f.k + 1, 0) AS prior,
               (m.res_epoch - b.first_buy) / 3600.0 AS lead_first, (m.res_epoch - b.last_buy) / 3600.0 AS lead_last
        FROM b
        JOIN read_parquet('{MARKETS_PATH}') m USING (mid)
        JOIN wm USING (wid, mid)
        JOIN read_parquet('{WALLETS_PATH}') w USING (wid)
        ASOF LEFT JOIN read_parquet('{FIRSTS_PATH}') f ON f.wid = b.wid AND f.first_epoch < wm.first_epoch
        WHERE m.payoff1 IS NOT NULL AND b.first_buy >= {CUTOVER_EPOCH}
    """)








############################################################
# main
############################################################
#
# Positions → population table (fresh / one-bet × won) →
# the TOP_N biggest wins of fresh or one-bet wallets with
# addresses and whether the F1 flag would have caught them.
#
# Used by:
#   - the command line (see header)
############################################################

def main():
    con = study_connect()
    positions(con)
    log(f"longshot positions: {con.execute('SELECT count(*) FROM pos').fetchone()[0]:,}")


    # STEP 1: the population the famous wins come from
    # ================================================
    pop = con.execute("""
        SELECT CASE WHEN n_markets_life = 1 THEN 'one_bet' WHEN fresh THEN 'fresh' ELSE 'other' END AS wallet,
               category, count(*) AS positions, count(DISTINCT wid) AS wallets,
               avg((payoff = 1)::INTEGER) AS win_rate, avg(vwap) AS mean_vwap,
               avg((payoff = 1)::INTEGER) / avg(vwap) AS win_over_vwap,
               sum((payoff = 1)::INTEGER * stake) / sum(stake) AS win_rate_stake_w, sum(stake) / sum(tokens) AS vwap_stake_w,
               sum(stake) AS stake, sum(pnl) AS pnl, sum(pnl) / sum(stake) AS pnl_per_stake,
               sum(pnl) FILTER (WHERE payoff = 1) AS pnl_winners, sum(pnl) FILTER (WHERE payoff < 1) AS pnl_losers
        FROM pos GROUP BY ALL ORDER BY 1, 2
    """).df()
    total = con.execute("""
        SELECT CASE WHEN n_markets_life = 1 THEN 'one_bet' WHEN fresh THEN 'fresh' ELSE 'other' END AS wallet,
               'ALL' AS category, count(*) AS positions, count(DISTINCT wid) AS wallets,
               avg((payoff = 1)::INTEGER) AS win_rate, avg(vwap) AS mean_vwap,
               avg((payoff = 1)::INTEGER) / avg(vwap) AS win_over_vwap,
               sum((payoff = 1)::INTEGER * stake) / sum(stake) AS win_rate_stake_w, sum(stake) / sum(tokens) AS vwap_stake_w,
               sum(stake) AS stake, sum(pnl) AS pnl, sum(pnl) / sum(stake) AS pnl_per_stake,
               sum(pnl) FILTER (WHERE payoff = 1) AS pnl_winners, sum(pnl) FILTER (WHERE payoff < 1) AS pnl_losers
        FROM pos GROUP BY ALL ORDER BY 1
    """).df()
    save(pd.concat([total, pop]), "cases_population")


    # STEP 2: the biggest wins of fresh / one-bet wallets
    # ===================================================
    top = con.execute(f"""
        SELECT p.* FROM pos p
        WHERE p.payoff = 1 AND (p.fresh OR p.n_markets_life = 1)
        ORDER BY p.pnl DESC LIMIT {TOP_N}
    """).df()
    wids = ", ".join(str(int(w)) for w in top.wid.unique())
    addr = con.execute(f"""
        SELECT wid, address FROM read_parquet('{ADDRESSES_V1}') WHERE wid IN ({wids})
        UNION
        SELECT DISTINCT hash(address) AS wid, address FROM trades_v2 WHERE hash(address) IN ({wids})
    """).df().drop_duplicates("wid")
    top = top.merge(addr, on="wid", how="left")


    # STEP 3: would the F1 flag have caught them, and what
    # did following it return?
    # ====================================================
    probes = con.execute(f"""
        SELECT p.* FROM read_parquet('{CACHE}/probes_v2.parquet') p
        SEMI JOIN top t ON t.wid = p.wid AND t.mid = p.mid AND t.s = p.s
        WHERE p.kind = 'ep1k'
    """).df()
    if len(probes):
        probes = derive(probes)
        probes = probes[rule_mask(probes, "F1", {"kind": "ep1k", "qmax": 0.20})]
        probes["fee_period"] = pd.to_datetime(probes.epoch, unit="s").dt.strftime("%Y-%m")
        probes = follow_frame(probes, load_fees())
        probes = probes[["wid", "mid", "s", "epoch", "q_own", "q_ask_30", "ret_30"]].rename(
            columns={"epoch": "flag_epoch", "q_own": "flag_q", "q_ask_30": "follow_entry", "ret_30": "follow_ret"})
        top = top.merge(probes, on=["wid", "mid", "s"], how="left")
    top["flagged"] = top.get("flag_epoch", pd.Series(index=top.index, dtype=float)).notna()
    cols = ["address", "question", "category", "stake", "vwap", "tokens", "pnl", "n_buys", "age", "prior",
            "n_markets_life", "fresh", "lead_first", "lead_last", "flagged"]
    cols += [c for c in ("flag_q", "follow_entry", "follow_ret") if c in top]
    top["first_buy"] = pd.to_datetime(top.first_buy, unit="s", utc=True)
    save(top[["first_buy"] + cols], "cases_top")








if __name__ == "__main__":
    main()
