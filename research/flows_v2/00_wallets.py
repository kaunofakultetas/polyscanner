############################################################
#  [*] 00_wallets — every wallet that ever traded
#
#  One row per address on the V1 tape (trades_v) or the V2
#  chain tape (trades_v2): its first fill anywhere and its
#  first V2 fill. 01_fetch keeps the USDC legs that touch
#  one of these wallets (a wallet is known here before its
#  first trade, so the money that arrives ahead of that
#  trade is kept too); the later steps date every flow
#  against the wallet's first fill.
#
#    python3 00_wallets.py
#
#  Writes cache/wallets.parquet (address, first_epoch,
#  first_epoch_v2 — NULL for V1-only wallets) and prints the
#  last block of the V2 export, 01_fetch's upper bound.
############################################################


import os
import sys

sys.path.insert(0, "/research/common")
import research_common as rc

OUT = "/research/flows_v2/cache"








if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    con = rc.connect(threads=2, memory="8GB")
    con.execute(f"""
        COPY (
            SELECT address, min(epoch) AS first_epoch, min(epoch) FILTER (WHERE v2) AS first_epoch_v2
            FROM (SELECT address, epoch, false AS v2 FROM trades_v
                  UNION ALL
                  SELECT address, epoch, true AS v2 FROM trades_v2)
            GROUP BY address
        ) TO '{OUT}/wallets.parquet.tmp' (FORMAT parquet, COMPRESSION zstd)
    """)
    os.rename(f"{OUT}/wallets.parquet.tmp", f"{OUT}/wallets.parquet")
    n, n2 = con.execute(f"SELECT count(*), count(first_epoch_v2) FROM read_parquet('{OUT}/wallets.parquet')").fetchone()
    last_block = con.execute("SELECT max(block) FROM trades_v2").fetchone()[0]
    print(f"{n:,} wallets ({n2:,} traded in V2); last V2 export block {last_block}")
