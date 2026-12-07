############################################################
#  [*] Locks — PostgreSQL advisory locks for single runners
#
#  advisory_lock(name) yields True if this process got the
#  session-level lock (pg_try_advisory_lock on crc32(name)),
#  False if another process holds it — the caller then skips
#  its run instead of waiting. Keeps overlapping cron runs,
#  a restarted daemon and a manual job from doing the same
#  work twice (the segment CAS would stop double writes
#  anyway; this avoids the wasted effort).
############################################################


import zlib
from contextlib import contextmanager

from django.db import connection








############################################################
# advisory_lock
############################################################
#
# Used by:
#   - ingest_live, attribute_pending commands
#   - ops run_job (one run per job at a time)
############################################################

@contextmanager
def advisory_lock(name):
    key = zlib.crc32(name.encode())
    with connection.cursor() as cur:
        cur.execute("SELECT pg_try_advisory_lock(%s)", [key])
        acquired = cur.fetchone()[0]
    try:
        yield acquired
    finally:
        if acquired:
            with connection.cursor() as cur:
                cur.execute("SELECT pg_advisory_unlock(%s)", [key])
