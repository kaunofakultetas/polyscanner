############################################################
#  [*] dbml_check — is database.dbml still the database?
#
#  Reads the drawn model from standard input, or from the
#  file its one argument names, and compares it with the
#  database this command runs against (ops/dbml.py holds the
#  rules: columns, keys, indexes, checks and the lines
#  between the tables). Prints every difference and fails
#  (exit status 1) when there is any, so a deploy script
#  that ends with it stops on a stale diagram; prints that
#  the file matches otherwise. The file lives at the repo
#  root, outside the container, so the deploy scripts pipe
#  it in through docker exec.
############################################################


import sys

from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from ops.dbml import check








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Compare database.dbml (stdin or a path) with the live database catalog"


    def add_arguments(self, parser):
        parser.add_argument("path", nargs="?", help="the DBML file (default: standard input)")






    ############################################################
    # Command.handle
    ############################################################
    #
    # The file's text, its differences, the verdict.
    ############################################################

    def handle(self, *args, **options):
        if options["path"]:
            with open(options["path"], encoding="utf-8") as source:
                text = source.read()
        else:
            text = sys.stdin.read()
        with connection.cursor() as cur:
            problems = check(text, cur)
        if problems:
            for problem in problems:
                self.stdout.write(f" - {problem}")
            raise CommandError(f"database.dbml differs from the database in {len(problems)} place(s)")
        self.stdout.write("database.dbml matches the database")
