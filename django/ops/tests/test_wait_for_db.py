############################################################
#  [*] wait_for_db tests — the start waits for the database
#
#  The command against a connection that fails the way a
#  starting PostgreSQL does: it must return at once when the
#  database answers, keep trying through every refusal with
#  the pause between the tries, name each reason once, and
#  let any other error through. And the start command itself
#  (Dockerfile) must call it before either server — the
#  order is the whole fix: a runserver started against a
#  database in recovery never serves.
############################################################


import io
from pathlib import Path
from unittest import mock

from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.db import OperationalError
from django.test import SimpleTestCase

APP = Path(__file__).resolve().parents[2]

RECOVERING = ('connection to server at "polyscanner-postgres" (172.18.1.4), port 5432 failed: FATAL:  the database '
              "system is not yet accepting connections\nDETAIL:  Consistent recovery state has not been yet reached.")
UNNAMED = 'could not translate host name "polyscanner-postgres" to address: Name or service not known'








############################################################
# WaitForDbTests
############################################################
#
# The command with the connection and the clock replaced:
# `answers` is what each attempt does in turn — an error to
# raise, or None for a connection that opens.
############################################################

class WaitForDbTests(SimpleTestCase):

    def wait(self, answers, *args):
        out = io.StringIO()
        with mock.patch("ops.management.commands.wait_for_db.connection") as connection, \
                mock.patch("ops.management.commands.wait_for_db.time.sleep") as sleep:
            connection.ensure_connection.side_effect = answers
            call_command("wait_for_db", *args, stdout=out)
        return out.getvalue(), connection, sleep


    def test_a_database_that_answers_is_not_waited_for(self):
        out, connection, sleep = self.wait([None])
        self.assertEqual(out, "")
        self.assertEqual(connection.ensure_connection.call_count, 1)
        sleep.assert_not_called()


    def test_it_tries_until_a_connection_opens(self):
        out, connection, sleep = self.wait([OperationalError(RECOVERING)] * 3 + [None], "--pause", "0.5")
        self.assertEqual(connection.ensure_connection.call_count, 4)
        self.assertEqual([call.args for call in sleep.call_args_list], [(0.5,)] * 3)
        # a failed attempt leaves no half-open connection behind
        self.assertEqual(connection.close.call_count, 3)
        self.assertIn("database ready after", out)


    def test_each_reason_is_said_once_without_the_servers_detail(self):
        out, _connection, _sleep = self.wait(
            [OperationalError(UNNAMED)] * 2 + [OperationalError(RECOVERING)] * 2 + [None])
        lines = out.splitlines()
        self.assertEqual(lines[:2], [f"waiting for the database: {UNNAMED}",
                                     f"waiting for the database: {RECOVERING.splitlines()[0]}"])
        self.assertEqual(len(lines), 3)
        self.assertNotIn("DETAIL", out)


    def test_another_error_ends_the_start(self):
        with self.assertRaises(ImproperlyConfigured):
            self.wait([ImproperlyConfigured("no DATABASE_URL")])








############################################################
# StartCommandTests
############################################################
#
# The image's start command, read from the Dockerfile: the
# wait must come first and the servers must depend on it.
############################################################

class StartCommandTests(SimpleTestCase):

    def test_the_wait_comes_before_both_servers(self):
        dockerfile = (APP / "Dockerfile").read_text(encoding="utf-8")
        command = dockerfile[dockerfile.index("\nCMD "):]
        wait = command.index("manage.py wait_for_db &&")
        self.assertLess(wait, command.index("manage.py runserver"))
        self.assertLess(wait, command.index("gunicorn config.wsgi"))
