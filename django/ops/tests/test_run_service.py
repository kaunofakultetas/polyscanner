############################################################
#  [*] run_service tests — a daemon stopped with its service
#
#  manage.py run_service as a service's container runs it: in
#  a child process with a pipe for stdin, and Django's shell
#  as the daemon. Closing the pipe — the container stopping —
#  gets the daemon its SIGTERM and a clean exit; a worker
#  forked while the watch runs starts and exits (the
#  backfill's workers, which would hang on a watch blocked in
#  sys.stdin); without a stream to watch the command refuses
#  to start.
############################################################


import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

APP = Path(__file__).resolve().parents[2]

# The daemon stand-in for the shell to run: reports its
# start, loops until SIGTERM, reports the stop — with FORK
# set, it first forks a worker the way the backfill does and
# reports how that worker ended
DAEMON = """
import multiprocessing, os, signal, time
stopping = []
signal.signal(signal.SIGTERM, lambda *_: stopping.append(1))
if os.environ.get("FORK"):
    worker = multiprocessing.get_context("fork").Process(target=lambda: None)
    worker.start()
    worker.join(10)
    print("worker", "hung" if worker.is_alive() else worker.exitcode, flush=True)
    if worker.is_alive():
        worker.kill()
print("started", flush=True)
while not stopping:
    time.sleep(0.05)
print("stopped", flush=True)
"""








############################################################
# RunServiceTests
############################################################

class RunServiceTests(SimpleTestCase):

    def start(self, stdin=subprocess.PIPE, **env):
        daemon = subprocess.Popen(
            [sys.executable, "manage.py", "run_service", "shell", "--no-imports", "-c", DAEMON],
            cwd=APP, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            env={**os.environ, **env},
        )
        self.addCleanup(lambda: daemon.poll() is None and daemon.kill())
        return daemon


    def until_started(self, daemon):
        lines = []
        for line in daemon.stdout:
            lines.append(line.strip())
            if lines[-1] == "started":
                break
        return lines


    def test_the_stream_ending_stops_the_daemon(self):
        daemon = self.start()
        self.assertEqual(self.until_started(daemon)[-1], "started")
        out, _ = daemon.communicate(timeout=30)                # closes stdin
        self.assertEqual((daemon.returncode, out.split()[-1:]), (0, ["stopped"]))


    def test_a_forked_worker_starts_and_exits_beside_the_watch(self):
        daemon = self.start(FORK="1")
        self.assertIn("worker 0", self.until_started(daemon))
        out, _ = daemon.communicate(timeout=30)
        self.assertEqual((daemon.returncode, out.split()[-1:]), (0, ["stopped"]))


    def test_without_a_stream_to_watch_it_refuses(self):
        daemon = self.start(stdin=subprocess.DEVNULL)
        out, _ = daemon.communicate(timeout=60)
        self.assertEqual(daemon.returncode, 1)
        self.assertIn("docker exec -i", out)
        self.assertNotIn("started", out)
