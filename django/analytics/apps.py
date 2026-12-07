############################################################
#  [*] App config — registers the exactly-once ingestion hook
#
#  ready() appends deltas.apply_rows to polyscanner's
#  ingest.fills.ROW_HOOKS, so every process that writes
#  fills (the live daemon, the backfill workers,
#  attribute_pending) maintains the aggregates in
#  the same transaction as the facts.
############################################################


from django.apps import AppConfig








############################################################
# AnalyticsConfig
############################################################
#
# Used by:
#   - INSTALLED_APPS ("analytics.apps.AnalyticsConfig")
############################################################

class AnalyticsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "analytics"


    def ready(self):
        from polyscanner.ingest.fills import ROW_HOOKS

        from .deltas import apply_rows

        if apply_rows not in ROW_HOOKS:
            ROW_HOOKS.append(apply_rows)
