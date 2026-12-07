############################################################
#  [*] App config — the crypto "Up or Down" app
#
#  Live identification of the crypto resolver's 5m / 15m /
#  1h / 4h / 1d markets (asset and window from on-chain
#  creation facts), the Binance reference feed and the fair
#  value served next to the market price (5m / 15m / 4h).
#  Nothing runs at import time: every process that starts
#  Django imports this app (the backfill workers too, on
#  their older image), so the websocket client is imported
#  inside the ingest_reference command only.
############################################################


from django.apps import AppConfig








############################################################
# UpdownConfig
############################################################
#
# Nothing overridden — no ready() hooks: identification and
# account learning are cron jobs (ops/jobs.py), the feed is
# the polyscanner-reference daemon.
#
# Used by:
#   - INSTALLED_APPS ("updown.apps.UpdownConfig")
############################################################

class UpdownConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "updown"
