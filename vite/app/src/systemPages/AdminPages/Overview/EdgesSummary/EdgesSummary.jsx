// -----------------------------------------------------------
//  [*] Overview — EdgesSummary
//
//  The "Edges" area of the dashboard — the research side of
//  the platform, marked like the research pages' verdicts by
//  the burgundy rule down its leading edge — fed by the list
//  of published studies:
//
//    GET /django/api/edges
//    GET /django/api/signals
//
//  The first lists the studies, each with study, title,
//  summary_md, results and loaded_at; the second is the
//  smart-money scanner, read here only for its ready flag
//  (false until the first build ships).
//
//  On the left, the newest findings — the headline sentences
//  of the published studies, each linking to its page — or,
//  while nothing is published, a note that the research is
//  still running. On the right, the five research areas as a
//  list, each marked "Published" or "Study in progress".
//
//  A failed read is never passed off as an answer. When the
//  study list cannot be read, the red QueryError (with its
//  retry) takes the findings' place, and neither the
//  published count nor the areas' status lines are shown —
//  none of them is known. When the scanner cannot be read,
//  its chip carries the failure instead of a readiness the
//  page does not know.
//
//  Split into (root component last):
//
//    AreaLink     — one research area as a row of the list
//    ScannerState — the smart-money scanner's chip
//    Findings     — the newest-findings block
//    EdgesSummary — the panel itself (default export)
//
//  Used by:
//    - Overview — the last row of the dashboard
// -----------------------------------------------------------

import { Link } from 'react-router-dom';
import ArrowForwardRoundedIcon from '@mui/icons-material/ArrowForwardRounded';
import HourglassTopRoundedIcon from '@mui/icons-material/HourglassTopRounded';

import QueryError from '@/components/Other/QueryError/QueryError';
import StatusChip from '@/components/Other/StatusChip/StatusChip';
import { errorDetail, errorText } from '@/utils/api';
import { EDGE_SECTIONS } from '@/utils/constants';
import { formatDate } from '@/utils/timestamps';
import { studyHeadlines } from '@/systemPages/AdminPages/Edges/edgeLabels';







// -----------------------------------------------------------
// AreaLink
// -----------------------------------------------------------
//
// A research area: icon, title and its status line, the
// whole row linking to its /edges/* page.
// While the study list could not be read (`unknown`) the
// status line is left out — the card claims neither state.
//
// Used by:
//   - EdgesSummary (below) — one per EDGE_SECTIONS entry
// -----------------------------------------------------------

function AreaLink({ section, published, unknown }) {

  const Icon = section.icon;

  return (
    <Link
      to={section.path}
      className="group no-underline flex items-center gap-3 rounded-[8px] px-3 py-2.5 -mx-3 hover:bg-[rgba(123,0,63,0.04)] transition-colors"
    >
      <Icon sx={{ fontSize: 20 }} className="shrink-0 text-primary" />
      <span className="min-w-0 flex-1 flex flex-wrap items-baseline justify-between gap-x-3">
        <span className="text-[14px] leading-snug font-semibold text-gray-800 group-hover:text-primary transition-colors">{section.title}</span>
        {!unknown && (
          <span className={`text-[12.5px] whitespace-nowrap ${published ? 'text-good-ink font-medium' : 'text-gray-500'}`}>
            {published ? `Published ${formatDate(published.loaded_at)}` : 'Study in progress'}
          </span>
        )}
      </span>
    </Link>
  );
}







// -----------------------------------------------------------
// ScannerState
// -----------------------------------------------------------
//
// The smart-money scanner's chip beside the findings:
// "Ready" once /signals answers ready, "Not ready yet"
// until its first build ships — or, when the read itself
// failed, the failure's short summary in red with the
// backend's sentence as the tooltip, the readiness being
// unknown then.
//
// Used by:
//   - Findings (below)
// -----------------------------------------------------------

function ScannerState({ ready, error }) {

  if (error) return <StatusChip tone="bad" label={errorText(error)} size="small" title={errorDetail(error)} />;
  if (ready) return <StatusChip tone="good" label="Ready" size="small" />;
  return <StatusChip tone="neutral" label="Not ready yet" size="small" />;
}







// -----------------------------------------------------------
// Findings
// -----------------------------------------------------------
//
// The newest findings of the published studies (two per
// study, newest study first) with the scanner's chip — or
// the "still running" note when nothing is out yet.
//
// Used by:
//   - EdgesSummary (below)
// -----------------------------------------------------------

function Findings({ studies, signalsReady, signalsError }) {

  // Two leads per study, the newest study's first, four in all
  const entries = studies
    .slice()
    .sort((a, b) => String(b.study.loaded_at).localeCompare(String(a.study.loaded_at)))
    .flatMap(({ section, study }) => studyHeadlines(study.summary_md, 2).map((headline) => ({ section, headline })))
    .slice(0, 4);

  if (!entries.length) {
    return (
      <div className="flex items-start gap-4 rounded-[10px] bg-gray-50 px-5 py-4">
        <span className="shrink-0 rounded-full p-2.5 bg-brand-soft text-primary flex">
          <HourglassTopRoundedIcon sx={{ fontSize: 22 }} />
        </span>
        <div className="flex-1 min-w-0">
          <div className="text-[15px] font-semibold text-gray-900">The research results are still being prepared</div>
          <p className="m-0 mt-1 text-[14px] text-gray-600 leading-relaxed max-w-[70ch]">
            Once the studies are published, their key findings show up here: market calibration gaps, effects in
            crypto Up/Down markets, smart-money positions and active trading signals.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2 pb-1">
        <span className="text-[13px] font-semibold text-gray-500">Latest findings</span>
        <span className="inline-flex items-center gap-2 text-[12.5px] text-gray-500">
          Smart-money scanner
          <ScannerState ready={signalsReady} error={signalsError} />
        </span>
      </div>
      <ul className="m-0 p-0 list-none flex flex-col divide-y divide-gray-200">
        {entries.map(({ section, headline }) => (
          <li key={headline} className="py-3">
            <Link to={section.path} className="group no-underline flex flex-col gap-0.5">
              <span className="text-[12.5px] font-semibold text-primary">{section.title}</span>
              <span className="text-[15px] leading-snug text-gray-900 group-hover:text-primary transition-colors">{headline}</span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}







// -----------------------------------------------------------
// EdgesSummary (default export)
// -----------------------------------------------------------
//
// `edges` is the /edges document, `signals` the /signals one
// (either may be null while loading); `edgesError` and
// `signalsError` are their failed reads, and `onRetry` asks
// for the study list again.
//
// Used by:
//   - Overview
// -----------------------------------------------------------

export default function EdgesSummary({ edges, signals, edgesError, signalsError, onRetry }) {

  // A failure counts only while there is no answer to show
  const listError = edges ? null : edgesError;
  const scannerError = signals ? null : signalsError;

  const byStudy = new Map((edges?.studies ?? []).map((study) => [study.study, study]));
  const published = EDGE_SECTIONS
    .filter((section) => byStudy.has(section.study))
    .map((section) => ({ section, study: byStudy.get(section.study) }));


  return (
    <section className="relative overflow-hidden bg-white rounded-[12px] border border-rule">
      <span aria-hidden="true" className="absolute left-0 inset-y-0 w-[4px] bg-primary" />

      <header className="flex flex-wrap items-start justify-between gap-3 pl-6 pr-5 sm:pl-7 sm:pr-6 pt-5">
        <div className="min-w-0">
          <h2 className="m-0 text-[19px] leading-tight font-semibold text-gray-900 tracking-[-0.01em]">Edges</h2>
          <p className="m-0 mt-1 text-[13.5px] text-gray-500">
            Research-backed market inefficiencies and signals
            {!listError && <> · {published.length} of {EDGE_SECTIONS.length} published</>}
          </p>
        </div>
        <Link to="/edges" className="group no-underline text-[14px] font-semibold text-primary inline-flex items-center gap-1">
          All edges <ArrowForwardRoundedIcon sx={{ fontSize: 17 }} className="transition-transform group-hover:translate-x-0.5" />
        </Link>
      </header>

      <div className="pl-6 pr-5 sm:pl-7 sm:pr-6 pt-4 pb-5 grid grid-cols-1 xl:grid-cols-12 gap-x-10 gap-y-5">
        <div className="xl:col-span-7 min-w-0">
          {listError
            ? <QueryError error={listError} onRetry={onRetry} />
            : <Findings studies={published} signalsReady={signals?.ready === true} signalsError={scannerError} />}
        </div>
        <div className="xl:col-span-5 min-w-0 flex flex-col xl:border-l xl:border-gray-200 xl:pl-8">
          {EDGE_SECTIONS.map((section) => (
            <AreaLink key={section.key} section={section} published={byStudy.get(section.study)} unknown={Boolean(listError)} />
          ))}
        </div>
      </div>
    </section>
  );
}
