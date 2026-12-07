############################################################
#  [*] Edges endpoints — the research behind every edge
#
#  The studies under research/ (calibration, crypto up/down,
#  trader skill, informed-flow signals, trader taxonomy) as
#  loaded by `manage.py load_research`: findings markdown and
#  the result tables behind their charts. The GUI's edge
#  pages render these next to the live figures, so every
#  number shown has its evidence one click away.
#
#    GET /django/api/edges                              — the studies
#    GET /django/api/edges/<study>                      — findings + table index
#    GET /django/api/edges/<study>/results/<name>       — one table's rows
#    GET /django/api/edges/calibration/live             — live recalibration gaps
############################################################


from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse

from analytics.api.common import ApiError, api_view, category_param, int_param, rnd, statement_timeout, to_api
from analytics.calibration import live_gaps
from analytics.models import CalibrationFit, ResearchResult, ResearchStudy

# The live calibration scan is shared by every poller for this long
LIVE_CACHE_SECONDS = 30








############################################################
# edges_list
############################################################
#
# GET /django/api/edges
#
# Every loaded study: title, executive summary (markdown),
# load time and how many result tables it carries. Empty
# list (not an error) before the first load_research run.
#
# Used by:
#   - vite edges overview ("Edges") and the dashboard
############################################################

@api_view
def edges_list(request):
    studies = ResearchStudy.objects.order_by("study")
    counts = {}
    for study_id in ResearchResult.objects.values_list("study_id", flat=True):
        counts[study_id] = counts.get(study_id, 0) + 1
    return JsonResponse({"studies": [
        {"study": s.study, "title": s.title, "summary_md": s.summary_md,
         "results": counts.get(s.study, 0), "loaded_at": to_api(s.loaded_at)}
        for s in studies
    ]})








############################################################
# edges_study
############################################################
#
# GET /django/api/edges/<study>
#
# One study: its full findings markdown and the index of its
# result tables (name, columns, row count, source file) —
# rows come from edges_result, table by table.
#
# Used by:
#   - vite edge pages (one per study)
############################################################

@api_view
def edges_study(request, study):
    record = ResearchStudy.objects.filter(study=study).first()
    if record is None:
        raise ApiError(404, f"no study {study}")
    return JsonResponse({
        "study": record.study,
        "title": record.title,
        "summary_md": record.summary_md,
        "findings_md": record.findings_md,
        "loaded_at": to_api(record.loaded_at),
        "results": [
            {"name": r.name, "columns": r.columns, "rows": r.meta.get("rows", len(r.rows)),
             "truncated": bool(r.meta.get("truncated")), "file": r.meta.get("file")}
            for r in record.results.order_by("name")
        ],
    })








############################################################
# edges_result
############################################################
#
# GET /django/api/edges/<study>/results/<name>
#
# One result table: columns and rows (numbers already
# numeric, empty cells null), capped at 20,000 rows by the
# loader (truncated tells).
#
# Used by:
#   - vite edge pages — charts and tables
############################################################

@api_view
def edges_result(request, study, name):
    result = ResearchResult.objects.filter(study_id=study, name=name).first()
    if result is None:
        raise ApiError(404, f"no result table {study}/{name}")
    return JsonResponse({
        "study": study,
        "name": name,
        "columns": result.columns,
        "rows": result.rows,
        "truncated": bool(result.meta.get("truncated")),
        "file": result.meta.get("file"),
        "loaded_at": to_api(result.loaded_at),
    })









############################################################
# edges_calibration_live
############################################################
#
# GET /django/api/edges/calibration/live
#
# Every market with two-sided maker fills in the last
# ?window= minutes (default 60, max 240): its point-in-time
# mid p_pit, the recalibrated p_adj of its group's fit, the
# gap edge1 = p_adj − p_pit, the observed half-spread, the
# taker fee per token at the cheap side's ask (the rate
# measured on chain, analytics/fees.py), and whether the
# gap clears spread + fee + margin (actionable).
# Biggest |edge1| first; ?category= and ?actionable=1 filter.
# INFORMATION, not a trade signal (research/calibration: no
# rule survived costs). Chain-discovered up/down markets
# carry no text, so their window — and fit — is unknown and
# they are left out. The scan over the last hour of fills
# takes seconds, so each (window, category) result is cached
# for LIVE_CACHE_SECONDS — the GUI polls it.
#
# Used by:
#   - vite calibration edge page — the live table
############################################################

@api_view
def edges_calibration_live(request):
    window = int_param(request, "window", 60, 5, 240)
    limit = int_param(request, "limit", 100, 1, 500)
    category = category_param(request)
    only_actionable = request.GET.get("actionable") in ("1", "true")

    key = f"edges:calibration:live:{window}:{category or ''}"
    gaps = cache.get(key)
    if gaps is None:
        with statement_timeout(15000), connection.cursor() as cur:
            gaps = live_gaps(cur, window_minutes=window, category=category, limit=5000)
        cache.set(key, gaps, LIVE_CACHE_SECONDS)
    if only_actionable:
        gaps = [g for g in gaps if g["actionable"]]

    return JsonResponse({
        "window_minutes": window,
        "fits": CalibrationFit.objects.count(),
        "markets": [
            {**g, "p_pit": rnd(g["p_pit"], 4), "p_adj": rnd(g["p_adj"], 4), "edge1": rnd(g["edge1"], 4),
             "half_spread": rnd(g["half_spread"], 4), "fee": rnd(g["fee"], 5), "last_fill_at": to_api(g["last_fill_at"]),
             "fit": {**g["fit"], "a": rnd(g["fit"]["a"], 4), "b": rnd(g["fit"]["b"], 4)}}
            for g in gaps[:limit]
        ],
    })
