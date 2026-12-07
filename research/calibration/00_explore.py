############################################################
#  [*] calibration/00_explore — data facts behind the study
#
#  Light, read-only look at the two views before the cache
#  is built: how many markets resolve per category, what
#  end_date / created_at look like, how the crypto up/down
#  slugs encode their window, which answer labels token1
#  carries, and how the parquet tape is laid out (row
#  groups sorted by block?). Prints only; the numbers it
#  prints are quoted in FINDINGS.md.
#
#    sudo -n docker run --rm --user 1000:1000 -e HOME=/tmp \
#      -v "$PWD/_DOWNLOAD:/download:ro" -v "$PWD/research:/research" \
#      polyscanner-research python3 /research/calibration/00_explore.py
############################################################


import pyarrow.parquet as pq

from calib_lib import open_con
from research_common import DOWNLOAD








############################################################
# show
############################################################
#
# Runs one query and prints it as an aligned text table —
# the whole output format of this script.
#
# Used by:
#   - main (below)
############################################################

def show(con, title, sql):
    print(f"\n== {title}")
    print(con.execute(sql).df().to_string(index=False, max_colwidth=70))








############################################################
# tape_layout
############################################################
#
# Reads only the parquet footer of users.parquet: row group
# count and the block_number / timestamp min-max of a few
# groups, which tells whether a time-window filter can skip
# row groups (the tape is written in block order).
#
# Used by:
#   - main (below)
############################################################

def tape_layout():
    meta = pq.ParquetFile(f"{DOWNLOAD}/users.parquet").metadata
    names = [meta.schema.column(i).name for i in range(meta.num_columns)]
    print(f"\n== users.parquet: {meta.num_rows:,} rows, {meta.num_row_groups} row groups, columns={names}")
    b = names.index("block_number")
    for g in [0, 1, meta.num_row_groups // 2, meta.num_row_groups - 2, meta.num_row_groups - 1]:
        s = meta.row_group(g).column(b).statistics
        print(f"   group {g:5d}: rows={meta.row_group(g).num_rows:>9,}  block {s.min:,} → {s.max:,}")








############################################################
# main
############################################################
#
# The market-side facts first (cheap), then the tape footer.
# No full scan of trades_v happens here — the cache builder
# does the one heavy pass.
#
# Used by:
#   - run by hand (docker run line in the header)
############################################################

def main():
    con = open_con()


    # STEP 1: market counts per category / resolution / neg-risk
    # ==========================================================
    show(con, "markets by category", """
        SELECT category, count(*) AS n, count(*) FILTER (WHERE resolved) AS n_resolved,
               count(*) FILTER (WHERE resolved AND neg_risk) AS n_res_negrisk,
               round(avg(win1), 3) AS mean_win1
        FROM markets_v GROUP BY 1 ORDER BY 2 DESC
    """)
    show(con, "column types", "DESCRIBE markets_v")


    # STEP 2: date columns and answer labels
    # ======================================
    show(con, "end_date / created_at coverage", """
        SELECT count(*) AS n, count(end_date) AS n_end, count(created_at) AS n_created,
               min(end_date) AS min_end, max(end_date) AS max_end,
               min(created_at) AS min_created, max(created_at) AS max_created
        FROM markets_v
    """)
    show(con, "answer1 / answer2 labels (top 12)", """
        SELECT answer1, answer2, count(*) AS n, count(*) FILTER (WHERE resolved) AS n_res,
               round(avg(win1), 3) AS mean_win1
        FROM markets_v GROUP BY 1, 2 ORDER BY 3 DESC LIMIT 12
    """)


    # STEP 3: crypto up/down windows — horizon and slug shape
    # =======================================================
    show(con, "crypto_updown horizons", """
        SELECT updown_horizon, count(*) AS n, count(*) FILTER (WHERE resolved) AS n_res,
               round(avg(win1), 3) AS mean_win1, min(end_date) AS first_end, max(end_date) AS last_end
        FROM markets_v WHERE category = 'crypto_updown' GROUP BY 1 ORDER BY 2 DESC
    """)
    show(con, "crypto_updown sample slugs", """
        SELECT updown_horizon, slug, question, created_at, end_date
        FROM markets_v WHERE category = 'crypto_updown'
        QUALIFY row_number() OVER (PARTITION BY updown_horizon ORDER BY random()) <= 3
        ORDER BY 1
    """)
    show(con, "sample non-updown markets", """
        SELECT category, neg_risk, slug, answer1, win1, created_at, end_date
        FROM markets_v WHERE category <> 'crypto_updown' AND resolved
        QUALIFY row_number() OVER (PARTITION BY category ORDER BY random()) <= 2
        ORDER BY 1
    """)


    # STEP 4: the tape's physical layout
    # ==================================
    tape_layout()








if __name__ == "__main__":
    main()
