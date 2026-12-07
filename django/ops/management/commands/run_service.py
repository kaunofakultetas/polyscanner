############################################################
#  [*] run_service — a daemon tied to its compose service
#
#  The daemons — polyscanner-live, polyscanner-reference,
#  polyscanner-backfill and polyscanner-backfill-discovery —
#  are docker CLI containers like polyscanner-cron: each
#  execs this inside polyscanner-django with its management
#  command and that command's arguments, so one image, one
#  environment and one host list serve them all.
#
#  A bare docker exec ties nothing to the container that
#  issued it: stopping that container leaves the process
#  running, and its restart starts a second copy. So each
#  service keeps the exec's stdin open (stdin_open, exec -i)
#  and this watches it: the stream ends when the service's
#  container stops or dies, and the command then gets the
#  SIGTERM a container stop used to send it — each daemon
#  finishes its step in flight and exits. Meanwhile the copy
#  the restart starts cannot advance beside it: the live
#  tail and the reference feed hold an advisory lock, the
#  backfill workers claim their segments. Without a stream to
#  watch (no -i, a terminal) this refuses to start rather
#  than run a daemon nothing could stop.
#
#  When polyscanner-django itself stops, its processes die
#  with it; the docker exec then fails, and the service's
#  restart policy runs it again once django is back.
############################################################


import argparse
import os
import signal
import stat
import threading

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

# How much of the stream one read takes — nothing writes to
# it, the read only waits for its end
READ_SIZE = 4096








############################################################
# watchable
############################################################
#
# Whether stdin is a stream that ends when the service's
# container goes: a pipe or a socket (docker exec -i hands
# the process a pipe). /dev/null would end at once, a
# terminal never.
#
# Used by:
#   - Command.handle (below)
############################################################

def watchable():
    try:
        mode = os.fstat(0).st_mode
    except OSError:
        return False
    return stat.S_ISFIFO(mode) or stat.S_ISSOCK(mode)








############################################################
# stop_on_eof
############################################################
#
# Blocks on file descriptor 0 until the stream ends, then
# sends this process SIGTERM; runs in a daemon thread beside
# the command. It reads the descriptor itself, never
# sys.stdin: a thread blocked in sys.stdin holds that
# stream's buffer lock, and the backfill's forked workers —
# which close sys.stdin as they start (multiprocessing does
# that) — would hang on it for good.
#
# Used by:
#   - Command.handle (below)
############################################################

def stop_on_eof():
    while os.read(0, READ_SIZE):
        pass
    os.kill(os.getpid(), signal.SIGTERM)








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Run a daemon command, stopped when its service's container stops (the exec's stdin ends)"


    def add_arguments(self, parser):
        parser.add_argument("command")
        parser.add_argument("args", nargs=argparse.REMAINDER)


    def handle(self, *args, **opts):
        if not watchable():
            raise CommandError("run_service needs a stream on stdin to watch (docker exec -i, stdin_open)")
        threading.Thread(target=stop_on_eof, daemon=True).start()
        call_command(opts["command"], *args)
