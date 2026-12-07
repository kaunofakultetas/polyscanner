############################################################
#  [*] load_research — research findings into the database
#
#    manage.py load_research [--dir /research] [--study NAME]
#
#  For every research/<study>/ that has a FINDINGS.md: the
#  markdown (whole, and its Executive summary section on its
#  own) into ResearchStudy, and every results/*.csv into a
#  ResearchResult (columns + rows, numbers parsed, capped at
#  MAX_ROWS rows). The GUI's edge pages read these, so the
#  evidence behind every signal sits next to it. Idempotent:
#  re-running replaces a study's rows; a CSV that
#  disappeared is removed.
#
#  research/ is mounted read-only into polyscanner-django at
#  /research. Run it after a study changes (cron job
#  load_research, or from the GUI). Loading the calibration
#  study also (re)seeds the CalibrationFit table from its
#  calib_scores table (analytics/calibration.py).
############################################################


import csv
import math
import re
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from analytics.calibration import seed_fits
from analytics.models import ResearchResult, ResearchStudy

MAX_ROWS = 20_000








############################################################
# _number
############################################################
#
# CSV cell → int / float / None / the original string. NaN
# and infinities become None (JSON has no such numbers).
############################################################

def _number(cell):
    if cell == "":
        return None
    try:
        value = int(cell)
        return value
    except ValueError:
        pass
    try:
        value = float(cell)
    except ValueError:
        return cell
    return value if math.isfinite(value) else None








############################################################
# _summary
############################################################
#
# The "Executive summary" section of a findings markdown
# (heading level 2 or 3, case-insensitive) — up to the next
# heading of the same or a higher level.
############################################################

def _summary(markdown):
    match = re.search(r"^(#{2,3})\s*executive summary\s*$", markdown, re.I | re.M)
    if not match:
        return ""
    level = len(match.group(1))
    rest = markdown[match.end():]
    end = re.search(rf"^#{{1,{level}}}\s", rest, re.M)
    return (rest[:end.start()] if end else rest).strip()








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Load research/<study>/FINDINGS.md and results/*.csv into the database"


    def add_arguments(self, parser):
        parser.add_argument("--dir", default="/research")
        parser.add_argument("--study", default="")


    def handle(self, *args, **opts):
        root = Path(opts["dir"])
        studies = [p for p in sorted(root.iterdir()) if (p / "FINDINGS.md").is_file()] if root.is_dir() else []
        if opts["study"]:
            studies = [p for p in studies if p.name == opts["study"]]
        for folder in studies:
            self._load(folder)
        self.stdout.write(f"loaded {len(studies)} studies from {root}")






    ############################################################
    # _load
    ############################################################
    #
    # One study, in one transaction: the findings, then every
    # result table; stale tables are deleted.
    ############################################################

    def _load(self, folder):
        markdown = (folder / "FINDINGS.md").read_text(encoding="utf-8", errors="replace")
        title = next((line.lstrip("# ").strip() for line in markdown.splitlines() if line.startswith("# ")), folder.name)

        with transaction.atomic():
            study, _ = ResearchStudy.objects.update_or_create(
                study=folder.name,
                defaults={"title": title[:255], "summary_md": _summary(markdown), "findings_md": markdown},
            )
            names = []
            for path in sorted((folder / "results").glob("*.csv")):
                with path.open(newline="", encoding="utf-8", errors="replace") as handle:
                    reader = csv.reader(handle)
                    columns = next(reader, [])
                    rows = []
                    truncated = False
                    for i, row in enumerate(reader):
                        if i >= MAX_ROWS:
                            truncated = True
                            break
                        rows.append([_number(cell) for cell in row])
                ResearchResult.objects.update_or_create(
                    study=study, name=path.stem,
                    defaults={"columns": columns, "rows": rows,
                              "meta": {"file": f"{folder.name}/results/{path.name}", "rows": len(rows), "truncated": truncated}},
                )
                names.append(path.stem)
            ResearchResult.objects.filter(study=study).exclude(name__in=names).delete()

            fits = 0
            if folder.name == "calibration":
                scores = ResearchResult.objects.filter(study=study, name="calib_scores").first()
                if scores is not None:
                    fits = seed_fits(scores)
        self.stdout.write(f"{folder.name}: {len(names)} result tables" + (f", {fits} calibration fits" if fits else ""))
