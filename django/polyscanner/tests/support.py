############################################################
#  [*] Test support — fills written the way ingestion does
#
#  The trades hypertable stores a fill compactly (the hash
#  as bytes, the wallets as registry ids, the amounts as
#  micro-units — polyscanner migration 0020), so a fixture
#  cannot INSERT the row a test thinks in. write_fills takes
#  rows under the names the code uses (fills.COLUMNS) and
#  hands them to the production writer, copy_rows: the
#  fixture's wallets are registered and its values stored
#  exactly as a live step would store them.
############################################################


from django.db import connection

from polyscanner.ingest.fills import COLUMNS, copy_rows








############################################################
# write_fills
############################################################
#
# Writes `rows` into trades, each a sequence of values for
# `columns` (names from fills.COLUMNS, in any subset and
# order — the address is the one a row cannot do without);
# the columns a fixture leaves out are NULL.
#
# Used by:
#   - polyscanner/tests/test_listing.py
#   - analytics/tests — test_api, test_fees, test_markouts,
#     test_repair
#   - ops/tests/test_check_references.py
############################################################

def write_fills(columns, rows):
    positions = [COLUMNS.index(column) for column in columns]
    fills = []
    for row in rows:
        fill = [None] * len(COLUMNS)
        for position, value in zip(positions, row, strict=True):
            fill[position] = value
        fills.append(fill)
    with connection.cursor() as cur:
        copy_rows(cur, fills)
