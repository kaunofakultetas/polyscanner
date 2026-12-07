############################################################
#  [*] Control — pause switches and heartbeats of ingestion
#
#  The thin layer between the control API (ops app) and the
#  ingestion processes: SystemState rows the daemons consult
#  between steps. A pause never interrupts a step — the step
#  in flight commits (or not) as usual, then the process
#  stops advancing that stream.
#
#    is_paused("live", "fills")     — skip the fills live tail
#    is_paused("backfill", "fills") — backfill workers idle
#    beat("live")                   — record a daemon tick
############################################################


import json

from django.utils import timezone

from ..models import SystemState








############################################################
# is_paused
############################################################
#
# Used by:
#   - ingest_live command — per stream, every tick
#   - backfill command — before claims and between steps
############################################################

def is_paused(target, stream):
    return SystemState.objects.filter(name=f"pause.{target}.{stream}", enabled=True).exists()








############################################################
# set_paused
############################################################
#
# `by` is the SystemUser who flipped the switch, or nothing
# outside the GUI — the row keeps the account and its
# e-mail as recorded then.
#
# Used by:
#   - ops control API (streams pause toggle)
############################################################

def set_paused(target, stream, paused, by=None):
    SystemState.objects.update_or_create(
        name=f"pause.{target}.{stream}",
        defaults={"enabled": paused, "updated_by": by.email if by else "", "updated_by_account": by},
    )








############################################################
# beat / last_beat
############################################################
#
# A daemon's liveness: beat() stamps now plus whatever the
# daemon reports (the live tail's safe head), last_beat()
# reads it back as a dict (None if never).
#
# Used by:
#   - ingest_live command — every tick
#   - ops control API / health — daemon liveness
#   - plan_v3_history command — does the running live tail
#     know V3?
############################################################

def beat(daemon, **info):
    SystemState.objects.update_or_create(
        name=f"heartbeat.{daemon}", defaults={"value": json.dumps({"at": timezone.now().isoformat(), **info})},
    )


def last_beat(daemon):
    row = SystemState.objects.filter(name=f"heartbeat.{daemon}").first()
    if not row or not row.value:
        return None
    try:
        return json.loads(row.value)
    except ValueError:
        return None
