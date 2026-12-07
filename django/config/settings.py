############################################################
#  [*] Django settings — the whole configuration in one file
#
#  Headless backend: no admin, no static files — Django
#  serves the JSON API (behind the GUI's session login) and
#  hosts the management commands the cron container and the
#  ingestion daemons run. Everything environment-specific
#  comes in through env variables (see docker-compose.yml):
#
#    DJANGO_DEBUG      — "True" enables debug mode
#    DJANGO_SECRET_KEY — session signing key
#    DATABASE_URL      — postgres://user:pass@host:5432/db
#    POLYGON_RPC_URLS  — Polygon JSON-RPC endpoints
#    POLYSCANNER_ADMIN_EMAIL / _PASSWORD — the GUI admin
#                        (ensure_admin)
############################################################


from pathlib import Path

import environ


ROOT_DIR = Path(__file__).resolve(strict=True).parent.parent
env = environ.Env()








############################################################
# General
############################################################
#
# Debug mode and the secret key come from the environment
# (never hardcoded). Timestamps are stored as aware UTC
# (USE_TZ); chain data arrives as UTC unix timestamps and
# stays that way.
############################################################

DEBUG = env.bool("DJANGO_DEBUG", False)
SECRET_KEY = env("DJANGO_SECRET_KEY")
TIME_ZONE = "Europe/Vilnius"
LANGUAGE_CODE = "en-us"
USE_I18N = True
USE_TZ = True








############################################################
# Hosting
############################################################
#
# The service only ever runs behind the Caddy endpoint, whose
# site block is a bare `:80` — it forwards whatever Host the
# client sent. Every host is accepted here because nothing in
# the service derives anything from it: no absolute URLs, no
# redirects, no host-dependent cookies. Should that change,
# pin ALLOWED_HOSTS to the real hostname (and constrain the
# Caddy site block to match) instead of trusting it here.
#
# No forwarded-header trust (USE_X_FORWARDED_HOST /
# SECURE_PROXY_SSL_HEADER): nothing reads request.get_host()
# or request.is_secure(), and trusting those headers would
# only turn client-supplied values into "facts".
############################################################

ALLOWED_HOSTS = ["*"]








############################################################
# Databases
############################################################
#
# One TimescaleDB (PostgreSQL 18) database, configured by
# the DATABASE_URL env variable, plain postgresql engine.
# ATOMIC_REQUESTS wraps every request in a transaction
# (management commands are NOT covered — they manage their own
# writes). Connections are kept for CONN_MAX_AGE seconds
# with a health check before reuse: under load a fresh
# connection plus the first hypertable query cost the API
# 0.3–1.5 s per request. BigAutoField matches the applied
# migrations — do not change it.
############################################################

DATABASES = {"default": env.db("DATABASE_URL", engine="django.db.backends.postgresql")}
DATABASES["default"]["ATOMIC_REQUESTS"] = True
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DJANGO_CONN_MAX_AGE", default=300)
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"








############################################################
# URLs
############################################################
#
# All routes live in one file (config/urls.py) under
# django/api/: the read API (views in analytics/api/), the
# login and the control panel (views in ops/api/).
# APPEND_SLASH is off because the API paths have no
# trailing slashes and redirecting POST requests would
# break them.
############################################################

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
APPEND_SLASH = False








############################################################
# Apps
############################################################
#
# Deliberately minimal — no django.contrib.admin / auth /
# staticfiles: the backend is headless and its GUI is the
# vite SPA. contrib.sessions carries the GUI login (a
# custom session scheme, see ops/auth.py). `polyscanner`
# owns the catalog, the trades hypertable and chain
# ingestion; `analytics` the derived aggregates (its
# ready() hooks into ingestion) and the read API; `ops`
# accounts, the cron job ledger, the audit log and the
# control API; `updown` the crypto up/down window map,
# the Binance reference feed and the live fair value.
############################################################

INSTALLED_APPS = [
    "django.contrib.sessions",

    "polyscanner",
    "analytics.apps.AnalyticsConfig",
    "ops.apps.OpsConfig",
    "updown.apps.UpdownConfig",
]








############################################################
# Middleware
############################################################
#
# No CSRF middleware (house pattern): the Caddy endpoint
# rejects cross-origin requests (Origin mismatch → 403),
# the session cookie is SameSite=Strict + HttpOnly, and
# every state-changing route is a POST with a JSON body.
# LoginRequiredMiddleware (after sessions) answers 401 to
# every API route but health and auth/* without a login.
############################################################

MIDDLEWARE = [
    # DB-backed sessions (the GUI login)
    "django.contrib.sessions.middleware.SessionMiddleware",

    # URL normalization, Content-Length, etc.
    "django.middleware.common.CommonMiddleware",

    # 401 for anonymous API calls
    "ops.auth.LoginRequiredMiddleware",
]








############################################################
# Sessions
############################################################
#
# The GUI's login cookie: server-side sessions in
# PostgreSQL (django_session), HttpOnly (scripts never see
# it), SameSite=Strict, gone when the browser closes and
# after 12 h at the latest. SESSION_COOKIE_SECURE defaults
# OFF so plain-http access (the stack's own port 80, local
# QA) can log in; set DJANGO_SESSION_COOKIE_SECURE=True where
# the site is only reached over TLS (BASE_URL https).
############################################################

SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_COOKIE_NAME = "polyscanner_session"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Strict"
SESSION_COOKIE_SECURE = env.bool("DJANGO_SESSION_COOKIE_SECURE", default=False)
SESSION_COOKIE_AGE = 12 * 60 * 60
SESSION_EXPIRE_AT_BROWSER_CLOSE = True








############################################################
# Templates
############################################################
#
# Only used by Django's debug error pages — the service
# itself is JSON-only.
############################################################

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
            ],
        },
    }
]








############################################################
# Security
############################################################
#
# The session cookie is hardened in the Sessions section
# above; framing/origin policy is governed at the edge — the
# Caddy endpoint answers 403 to any cross-origin request
# (its CSP block exists but is currently commented out in
# endpoint/Caddyfile).
############################################################








############################################################
# Logging
############################################################
#
# Everything goes to the console — that is what
# `docker logs polyscanner-django` shows. INFO and above by
# default; the handler itself allows DEBUG so a single
# logger level change is enough when digging into a problem.
############################################################

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "%(levelname)s %(asctime)s %(module)s "
            "%(process)d %(thread)d %(message)s"
        }
    },
    "handlers": {
        "console": {
            "level": "DEBUG",
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        }
    },
    "root": {"level": "INFO", "handlers": ["console"]},
}








############################################################
# Jobs — plain cron, no task queue
############################################################
#
# There is no broker and no task queue: periodic work is
# management commands fired by the polyscanner-cron
# container (busybox crond → `docker exec polyscanner-django
# python3 manage.py run_job <name>`), registered in
# ops/jobs.py (cron/crontab is generated from it), and the
# continuous processes are plain daemons — polyscanner-live
# (ingest_live --loop), polyscanner-reference and the
# backfill workers — that run in polyscanner-django too,
# each fired by a docker CLI container of its own through
# ops run_service. The GUI's "run now" queues a JobRun row
# that cron's every-minute dispatcher executes.
############################################################








############################################################
# Polygon / Polymarket
############################################################
#
# Chain ingestion (polyscanner/ingest/):
#
#   POLYGON_RPC_URLS     — comma-separated JSON-RPC endpoints,
#                          tried in rotation on failure. The
#                          free drpc default refuses eth_getLogs
#                          spans above ~100 blocks (code 35) —
#                          put the Alchemy URL FIRST when its key
#                          arrives and raise SCANNER_CHUNK_SIZE.
#                          POLYGON_RPC_URL (single) still works.
#   SCANNER_CHUNK_SIZE   — blocks per eth_getLogs call (and per
#                          live-tail step)
#   SCANNER_BACKFILL_STEP — blocks per fills backfill step: fetched
#                          SCANNER_CHUNK_SIZE at a time, written and
#                          folded in ONE transaction, so a busy
#                          wallet × market row is upserted once per
#                          step, not once per call — random ledger
#                          IO, not the RPC, bounds the backfill
#   SCANNER_CONFIRMATIONS — blocks kept behind the head when the
#                          RPC cannot name the finalized block (the
#                          live tail follows finality, ~5 s behind;
#                          rows are never corrected after a reorg)
#   DISCOVERY_ENABLED    — the on-chain market discovery stream
#                          (ingest/discovery.py); off until it is
#                          verified against the parquet catalog
#
# DOWNLOAD_DIR: the pre-downloaded Polymarket datasets
# (markets.parquet, users.parquet), mounted read-only.
############################################################

POLYGON_RPC_URL = env("POLYGON_RPC_URL", default="https://polygon.drpc.org")
POLYGON_RPC_URLS = env.list("POLYGON_RPC_URLS", default=[POLYGON_RPC_URL])
SCANNER_CHUNK_SIZE = env.int("SCANNER_CHUNK_SIZE", default=100)
SCANNER_BACKFILL_STEP = env.int("SCANNER_BACKFILL_STEP", default=1000)
SCANNER_CONFIRMATIONS = env.int("SCANNER_CONFIRMATIONS", default=50)
DISCOVERY_ENABLED = env.bool("DISCOVERY_ENABLED", default=False)
DOWNLOAD_DIR = env("DOWNLOAD_DIR", default="/download")
