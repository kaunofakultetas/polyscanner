############################################################
#  [*] Live daemon tests — the stall watchdog
#
#  ingest_live's dead-man switch without a network: a daemon
#  whose last tick finished within STALL_LIMIT is healthy,
#  one stuck past it reports a stall (and logs why), so the
#  watchdog thread exits the process for the container's
#  restart policy to bring it back.
############################################################


from django.test import SimpleTestCase

from polyscanner.management.commands.ingest_live import STALL_LIMIT, Command








############################################################
# WatchdogTests
############################################################

class WatchdogTests(SimpleTestCase):

    def test_a_fresh_tick_is_healthy(self):
        command = Command()
        command.last_tick = 1000.0
        self.assertFalse(command._stalled(1000.0 + STALL_LIMIT))


    def test_a_hung_tick_is_a_stall(self):
        command = Command()
        command.last_tick = 1000.0
        with self.assertLogs("polyscanner.live", level="ERROR") as logs:
            self.assertTrue(command._stalled(1000.0 + STALL_LIMIT + 1))
        self.assertIn("exiting so the container restarts", logs.output[0])
