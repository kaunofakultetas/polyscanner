############################################################
#  [*] App config — registers the polyscanner Django app
#
#  Stock AppConfig; BigAutoField matches the project-wide
#  DEFAULT_AUTO_FIELD in settings.
############################################################


from django.apps import AppConfig








############################################################
# PolyscannerConfig
############################################################
#
# Nothing overridden — no ready() hooks; periodic jobs are
# management commands run by cron (ops/jobs.py).
#
# Used by:
#   - INSTALLED_APPS ("polyscanner") in config/settings.py
############################################################

class PolyscannerConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'polyscanner'
