// -----------------------------------------------------------
//  [*] Edges — EdgePage
//
//  The shared frame of every /edges/* research page: the
//  breadcrumb back to the section, the heading from
//  EDGE_SECTIONS (icon, title, one-sentence summary) and a
//  body that follows the study's state (useStudy):
//
//    loading — spinner
//    missing — the study is not published yet (404): a
//              "Study in progress" notice, the page's KPI tiles
//              as "—" and its `placeholder` cards (the final
//              layout, waiting for data)
//    error   — the error with retry
//    ready   — the page's own `children` (bespoke charts),
//              or — for a study published before its page
//              was built — the generic view: the result
//              tables browser and the report
//
//  A published study also gets, in the heading, the
//  "Published …" chip and the "Study report" button that
//  scrolls to its report (StudyReport, #report). A link
//  with a hash (/edges/crypto-updown#identification) scrolls to
//  that section once it has rendered (useHashScroll) — the
//  SPA router does not.
//
//  Split into (root component last):
//
//    HASH_WAIT     — how long a hash target is waited for
//    useHashScroll — scroll to the URL hash's section
//    Breadcrumb    — "Edges › …"
//    ReportButton  — scroll to #report
//    GenericStudy  — the view of a study without its own page
//    EdgePage      — the frame (default export)
//
//  Used by:
//    - Calibration, CryptoUpDown, SmartMoney, Signals,
//      TraderTaxonomy
// -----------------------------------------------------------

import { useEffect } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Alert, Button } from '@mui/material';
import ChevronRightRoundedIcon from '@mui/icons-material/ChevronRightRounded';
import HourglassTopRoundedIcon from '@mui/icons-material/HourglassTopRounded';
import MenuBookRoundedIcon from '@mui/icons-material/MenuBookRounded';
import CheckCircleRoundedIcon from '@mui/icons-material/CheckCircleRounded';

import AdminPageLayout from '@/systemPages/AdminPages/AdminPageLayout';
import StatTile from '@/components/Admin/Widget/StatTile';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import PageTitle from '@/components/Other/PageTitle/PageTitle';
import QueryError from '@/components/Other/QueryError/QueryError';
import StatusChip from '@/components/Other/StatusChip/StatusChip';
import { EDGE_SECTIONS } from '@/utils/constants';
import { EMPTY } from '@/utils/format';
import { formatDate } from '@/utils/timestamps';

import ResultTableBrowser from '../ResultTableBrowser/ResultTableBrowser';
import StudyReport from '../StudyReport/StudyReport';


// A hash target not rendered within this is given up (ms)
const HASH_WAIT = 6000;







// -----------------------------------------------------------
// useHashScroll
// -----------------------------------------------------------
//
// Once the page is ready, look for the element the URL hash
// names every 200 ms (sections render as their tables load)
// and scroll it into view — for at most HASH_WAIT ms.
//
// Used by:
//   - EdgePage (below)
// -----------------------------------------------------------

function useHashScroll(ready) {

  const { hash } = useLocation();

  useEffect(() => {
    if (!ready || !hash) return undefined;
    const id = decodeURIComponent(hash.slice(1));
    const started = Date.now();
    const timer = setInterval(() => {
      const target = document.getElementById(id);
      if (!target && Date.now() - started < HASH_WAIT) return;
      clearInterval(timer);
      target?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 200);
    return () => clearInterval(timer);
  }, [ready, hash]);
}







// -----------------------------------------------------------
// Breadcrumb
// -----------------------------------------------------------
//
// The way back to the edges home, above the heading.
//
// Used by:
//   - EdgePage (below)
// -----------------------------------------------------------

function Breadcrumb({ label }) {
  return (
    <nav aria-label="Breadcrumb" className="mb-2 flex items-center gap-1 text-[13px] text-gray-500 min-w-0">
      <Link to="/edges" className="no-underline text-primary hover:underline shrink-0">Edges</Link>
      <ChevronRightRoundedIcon sx={{ fontSize: 16 }} className="shrink-0" />
      <span className="truncate">{label}</span>
    </nav>
  );
}







// -----------------------------------------------------------
// ReportButton
// -----------------------------------------------------------
//
// "Study report": smooth-scrolls the page to the study
// report (the content scrolls inside <main>, so the browser's
// own hash jump is replaced by scrollIntoView).
//
// Used by:
//   - EdgePage (below) — in the heading of a published study
// -----------------------------------------------------------

function ReportButton() {
  return (
    <Button
      size="small"
      variant="outlined"
      startIcon={<MenuBookRoundedIcon />}
      href="#report"
      onClick={(event) => {
        event.preventDefault();
        document.getElementById('report')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }}
    >
      Study report
    </Button>
  );
}







// -----------------------------------------------------------
// GenericStudy
// -----------------------------------------------------------
//
// A published study whose page has no bespoke charts yet:
// a note saying so, the raw result tables and the report.
//
// Used by:
//   - EdgePage (below) — state "ready" without children
// -----------------------------------------------------------

function GenericStudy({ doc }) {
  return (
    <>
      <Alert severity="info" sx={{ borderRadius: '12px' }}>
        The study is published. While this page's charts are being prepared, its result tables and the full report are below.
      </Alert>
      <ResultTableBrowser study={doc.study} results={doc.results} />
      <StudyReport doc={doc} />
    </>
  );
}







// -----------------------------------------------------------
// EdgePage (default export)
// -----------------------------------------------------------
//
// Takes the page's `sectionKey` in EDGE_SECTIONS (its
// heading), the `study` as useStudy hands it over — none
// counts as missing — and what to show around it: `tiles`,
// the KPI tiles (label, icon, sub line) shown with an EMPTY
// value while the study is missing; `placeholder`, the
// pending chart cards of the final layout; and `children`,
// the page's bespoke sections once the study is ready.
// Without children a ready study gets the generic view.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function EdgePage({ sectionKey, study, tiles = [], placeholder, children }) {

  const section = EDGE_SECTIONS.find((s) => s.key === sectionKey);
  const state = study?.state ?? 'missing';
  const doc = study?.doc;
  useHashScroll(state === 'ready');


  let body = null;
  if (state === 'loading') body = <PageLoading label="Loading the study…" minHeight={320} />;
  else if (state === 'error') body = <QueryError error={study.error} onRetry={study.refetch} />;
  else if (state === 'ready') body = children ?? <GenericStudy doc={doc} />;
  else {
    body = (
      <>
        <Alert severity="info" icon={<HourglassTopRoundedIcon />} sx={{ borderRadius: '12px' }}>
          This page's study is still running. The layout is final — the charts and tables fill in once the study is
          published to the edges API.
        </Alert>

        {tiles.length > 0 && (
          <div className="grid grid-cols-1 min-[480px]:grid-cols-2 xl:grid-cols-4 gap-x-6 gap-y-5">
            {tiles.map((tile) => (
              <StatTile key={tile.label} label={tile.label} value={tile.value ?? EMPTY} sub={tile.sub ?? 'Waiting for the study\'s data'} />
            ))}
          </div>
        )}

        {placeholder}
      </>
    );
  }


  return (
    <AdminPageLayout>
      <Breadcrumb label={section.title} />
      <PageTitle title={section.title} subtitle={section.summary}>
        {state === 'ready' && (
          <>
            <StatusChip tone="good" label={`Published ${formatDate(doc.loaded_at)}`} icon={CheckCircleRoundedIcon} />
            <ReportButton />
          </>
        )}
        {state === 'missing' && <StatusChip tone="info" label="Study in progress" icon={HourglassTopRoundedIcon} />}
      </PageTitle>

      <div className="flex flex-col gap-4">
        {body}
      </div>
    </AdminPageLayout>
  );
}
