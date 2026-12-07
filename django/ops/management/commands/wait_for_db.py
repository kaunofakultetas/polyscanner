############################################################
#  [*] wait_for_db — hold the start until PostgreSQL answers
#
#    manage.py wait_for_db [--pause 2]
#
#  The first step of the container's start command
#  (Dockerfile). The API server must not start before the
#  database accepts connections: runserver checks the
#  migrations as it starts, and when that check cannot
#  connect, the server thread dies while the auto-reloader
#  around it lives on, waiting for a file to change — the
#  container looks up and nothing listens on port 8000.
#  That is what a reboot of the host did on 2026-11-17:
#  Docker started the containers together, PostgreSQL was
#  still replaying its log, and the API stayed dead for
#  sixteen days, until someone tried to sign in.
#
#  Tries a connection every --pause seconds for as long as
#  it takes — without the database the container has
#  nothing to do — and returns as soon as one opens. Every
#  way a connection fails counts as "not yet": the server
#  starting up or in recovery, the port still closed, the
#  name of a container Docker has not started. It says why
#  it waits once per reason, flushed at once so the line is
#  in docker logs while it waits, and how long it took.
#  Any other error ends the command, and with it the start:
#  the container exits and its restart policy tries again.
############################################################


import time

from django.core.management.base import BaseCommand
from django.db import OperationalError, connection








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Wait until the database accepts connections"

    # The system checks import the whole project; this runs
    # before anything else may assume a database
    requires_system_checks = []


    def add_arguments(self, parser):
        parser.add_argument("--pause", type=float, default=2.0, help="seconds between two attempts")






    ############################################################
    # Command.handle
    ############################################################
    #
    # One attempt per round. A failed attempt leaves no
    # connection behind (closed, so the next round dials
    # again); its reason is the first line of the driver's
    # message, the rest being the server's detail and hint.
    ############################################################

    def handle(self, *args, **opts):
        started = time.monotonic()
        reason = None
        while True:
            try:
                connection.ensure_connection()
                break
            except OperationalError as exc:
                said = (str(exc).strip().splitlines() or ["no connection"])[0]
                if said != reason:
                    reason = said
                    self.stdout.write(f"waiting for the database: {reason}")
                    self.stdout.flush()
                connection.close()
                time.sleep(opts["pause"])
        if reason is not None:
            self.stdout.write(f"database ready after {time.monotonic() - started:.0f} s")
            self.stdout.flush()
