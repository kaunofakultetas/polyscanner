############################################################
#  [*] URL routing — the complete /django/* surface
#
#  Every route of the service in one file, grouped by area,
#  with each group's imports next to its paths — so this
#  file reads as a table of contents for the whole API.
#
#  Caddy proxies /django/* here WITHOUT stripping the
#  prefix, so every path carries django/ explicitly. No
#  trailing slashes anywhere (APPEND_SLASH is off in
#  settings.py). Every route but health and auth/* needs a
#  GUI login (ops/auth.py middleware answers 401); the Caddy
#  endpoint is the only way in and refuses cross-origin
#  requests. The read side lives in analytics/api/, login
#  and the control panel in ops/api/; swagger/swagger.yaml
#  documents every route here.
############################################################


from django.urls import path


# Initialize the urlpatterns list
urlpatterns = []








############################################################
# Auth — the GUI login
############################################################
#
# Public by design: login, logout and the session probe the
# GUI calls on every page load.
#
# Views live in ops/api/auth_views.py.
############################################################

from ops.api.auth_views import login_view, logout_view, me_view

urlpatterns += [
    path("django/api/auth/login", login_view),                                       # POST — {email, password} → session
    path("django/api/auth/logout", logout_view),                                     # POST — end the session
    path("django/api/auth/me", me_view),                                             # GET  — who is logged in, or 401
]








############################################################
# System — pipeline health
############################################################
#
# Live tails, backfill progress, data freshness, analytics
# and compression flags, the newest reconciliation run.
#
# Views live in analytics/api/system_views.py.
############################################################

from analytics.api.system_views import health

urlpatterns += [
    path("django/api/health", health),                                               # GET — status, streams, freshness
]








############################################################
# Markets — catalog, stats, holders, candles, fills
############################################################
#
# The traded-market list and search, one market with its
# tokens, resolution, stats and top holders, hourly
# candles from the continuous aggregate, a bounded recent
# window of raw fills, and its smart-money panel.
#
# Views live in analytics/api/markets_views.py.
############################################################

from analytics.api.markets_views import market_candles, market_detail, market_smart_money, market_trades, markets_list

urlpatterns += [
    path("django/api/markets", markets_list),                                        # GET — list / search, limit + offset
    path("django/api/markets/<str:condition_id>", market_detail),                    # GET — catalog, tokens, stats, holders
    path("django/api/markets/<str:condition_id>/candles", market_candles),           # GET — hourly OHLC, ≤ 90 days per call
    path("django/api/markets/<str:condition_id>/trades", market_trades),             # GET — fills of the last ≤ 7 days, keyset
    path("django/api/markets/<str:condition_id>/smart-money", market_smart_money),   # GET — skilled wallets' positions and flow
]








############################################################
# Wallets — profiles, fills, leaderboard
############################################################
#
# One wallet's stats and positions with PnL, its own fills
# in a ≤ 90-day window, and the ranked wallet list.
#
# Views live in analytics/api/wallets_views.py.
############################################################

from analytics.api.wallets_views import leaderboard, wallet_detail, wallet_trades

urlpatterns += [
    path("django/api/wallets/<str:address>", wallet_detail),                         # GET — stats + positions page
    path("django/api/wallets/<str:address>/trades", wallet_trades),                  # GET — the wallet's fills, keyset
    path("django/api/leaderboard", leaderboard),                                     # GET — ranked by pnl / roi / volume / skill
]








############################################################
# Edges — the research behind the signals
############################################################
#
# The loaded research studies: findings and the result
# tables behind their charts (manage.py load_research).
#
# Views live in analytics/api/edges_views.py.
############################################################

from analytics.api.edges_views import edges_calibration_live, edges_list, edges_result, edges_study

urlpatterns += [
    path("django/api/edges", edges_list),                                            # GET — the studies
    path("django/api/edges/calibration/live", edges_calibration_live),               # GET — live recalibration gaps
    path("django/api/edges/<str:study>", edges_study),                               # GET — findings + table index
    path("django/api/edges/<str:study>/results/<str:name>", edges_result),           # GET — one table's rows
]








############################################################
# Signals — the smart-money scanner
############################################################
#
# Every live, unresolved market with where its skilled
# wallets stand (research/signals — analytics, not trade
# triggers). The per-market panel is under Markets.
#
# Views live in analytics/api/signals_views.py.
############################################################

from analytics.api.signals_views import signals

urlpatterns += [
    path("django/api/signals", signals),                                             # GET — skilled positions and flow, hourly
]








############################################################
# Up/Down — live crypto windows and their fair value
############################################################
#
# The crypto resolver's 5m / 15m / 4h windows identified on
# chain, priced against Binance (research/crypto_updown P3)
# next to the market's last maker price, one window's
# per-second path, and the identification / feed monitors.
#
# Views live in updown/api/updown_views.py.
############################################################

from updown.api.updown_views import updown_efficiency, updown_health, updown_live, updown_window

urlpatterns += [
    path("django/api/updown/live", updown_live),                                     # GET — active windows: FV vs market, 1 s cache
    path("django/api/updown/windows/<str:condition_id>", updown_window),             # GET — one window's per-second path + outcome
    path("django/api/updown/health", updown_health),                                 # GET — coverage, creators, lead, feed, daemon
    path("django/api/updown/efficiency", updown_efficiency),                         # GET — daily P5 monitor per asset × horizon
]








############################################################
# Control — the system panel
############################################################
#
# Streams, jobs (the cron ledger), pauses, retries,
# compression, candles, reconciliation and the audit log.
# Every POST is audited.
#
# Views live in ops/api/control_views.py.
############################################################

from ops.api.control_views import audit, candles_refresh, compression, job_run, job_run_detail, job_runs
from ops.api.control_views import job_toggle, overview, reconcile, segments_retry, stream_pause

urlpatterns += [
    path("django/api/control/overview", overview),                                   # GET  — the whole panel
    path("django/api/control/jobs/runs", job_runs),                                  # GET  — run history
    path("django/api/control/jobs/runs/<int:run_id>", job_run_detail),               # GET  — one run + output
    path("django/api/control/jobs/<str:name>", job_toggle),                          # POST — {enabled}
    path("django/api/control/jobs/<str:name>/run", job_run),                         # POST — queue a run
    path("django/api/control/streams/<str:stream>/pause", stream_pause),             # POST — {target, paused}
    path("django/api/control/segments/retry", segments_retry),                       # POST — {stream}
    path("django/api/control/reconcile", reconcile),                                 # POST — queue verify_ingestion
    path("django/api/control/compression", compression),                             # POST — {enabled}
    path("django/api/control/candles/refresh", candles_refresh),                     # POST — {since, until}
    path("django/api/control/audit", audit),                                         # GET  — recent actions
]








############################################################
# Error handlers — JSON 404 / 500
############################################################
#
# Unknown paths and crashes answer in the API's JSON error
# format too (Django uses these only with DEBUG off).
############################################################

handler404 = "analytics.api.common.not_found"
handler500 = "analytics.api.common.server_error"
