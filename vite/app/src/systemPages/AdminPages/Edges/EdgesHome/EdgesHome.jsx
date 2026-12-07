// -----------------------------------------------------------
//  [*] Edges — EdgesHome (route /edges, "Edges")
//
//  The section's home: what "edges" means here — research-
//  backed, reproducible inefficiencies of Polymarket prices
//  and traders — and the index of the research areas
//  (EDGE_SECTIONS), set like the contents page of a report:
//  one row per area in a single panel, its title and summary
//  on the left, its headline findings beside them, the way
//  in on the right. From the list of published studies:
//
//    GET /django/api/edges
//
//  The answer lists the studies, each with study, title,
//  summary_md, results and loaded_at.
//
//  A published study's row shows when it was loaded, how
//  many result tables it has and its own headline findings
//  (the bold lead of each top-level point of its summary, in
//  the study's language — English); an unpublished one shows
//  "Study in progress" and what its page will contain. Studies
//  land one by one, so this page always lists whatever
//  exists — published studies outside the research areas
//  (methods, SUPPORTING_STUDIES) in a panel below, linked to
//  where their page shows them.
//
//  Split into (root component last):
//
//    SectionCard       — one research area (a row of the index)
//    SupportingStudies — the published methods studies
//    EdgesHome         — the page itself (default export)
// -----------------------------------------------------------

import { Link } from 'react-router-dom';
import Skeleton from '@mui/material/Skeleton';
import ArrowForwardRoundedIcon from '@mui/icons-material/ArrowForwardRounded';
import HourglassTopRoundedIcon from '@mui/icons-material/HourglassTopRounded';
import CheckCircleRoundedIcon from '@mui/icons-material/CheckCircleRounded';

import AdminPageLayout from '@/systemPages/AdminPages/AdminPageLayout';
import Panel from '@/components/Admin/Widget/Panel';
import PageTitle from '@/components/Other/PageTitle/PageTitle';
import QueryError from '@/components/Other/QueryError/QueryError';
import StatusChip from '@/components/Other/StatusChip/StatusChip';
import useFetchData from '@/hooks/useFetchData';
import { apiUrl } from '@/utils/api';
import { EDGE_SECTIONS, SUPPORTING_STUDIES } from '@/utils/constants';
import { formatNumber } from '@/utils/format';
import { formatDate } from '@/utils/timestamps';
import { studyHeadlines } from '../edgeLabels';







// -----------------------------------------------------------
// SectionCard
// -----------------------------------------------------------
//
// A research area as one row of the index, the whole row a
// link: icon, title, summary and the study's state on the
// left; the published study's headline findings (or the
// planned views of one in progress) in the middle; the way
// in on the right, its arrow nudging under the pointer.
//
// Used by:
//   - EdgesHome (below) — one per EDGE_SECTIONS entry
// -----------------------------------------------------------

function SectionCard({ section, published, loading }) {

  const Icon = section.icon;
  const headlines = published ? studyHeadlines(published.summary_md, 3) : [];

  return (
    <Link
      to={section.path}
      className="group no-underline grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)_auto] gap-x-10 gap-y-4 px-5 sm:px-6 py-6 transition-colors hover:bg-[rgba(123,0,63,0.025)]"
    >
      <div className="min-w-0">
        <div className="flex items-center gap-2.5">
          <Icon sx={{ fontSize: 22 }} className="text-primary shrink-0" />
          <h2 className="m-0 text-[19px] leading-tight font-semibold text-gray-900 tracking-[-0.01em] group-hover:text-primary transition-colors">{section.title}</h2>
        </div>
        <p className="m-0 mt-2 text-[14.5px] text-gray-600 leading-relaxed max-w-[60ch]">{section.summary}</p>
        <div className="mt-3">
          {loading
            ? <Skeleton variant="rounded" width={140} height={22} />
            : published
              ? <StatusChip tone="good" label={`Published ${formatDate(published.loaded_at)}`} icon={CheckCircleRoundedIcon} size="small" />
              : <StatusChip tone="info" label="Study in progress" icon={HourglassTopRoundedIcon} size="small" />}
        </div>
      </div>

      {published ? (
        <div className="min-w-0">
          <div className="text-[13px] font-semibold text-gray-500">
            Key findings · {formatNumber(published.results)} result tables
          </div>
          <ul className="m-0 mt-2 pl-[18px] text-[14px] leading-snug text-gray-800 flex flex-col gap-1.5 marker:text-primary/60">
            {headlines.map((headline) => <li key={headline}>{headline}</li>)}
          </ul>
        </div>
      ) : (
        <div className="min-w-0">
          <ul className="m-0 pl-[18px] text-[14px] leading-snug text-gray-500 flex flex-col gap-1 marker:text-gray-400">
            {section.planned.map((item) => <li key={item}>{item}</li>)}
          </ul>
        </div>
      )}

      <span className="self-start inline-flex items-center gap-1 text-[14px] font-semibold text-primary whitespace-nowrap">
        {published ? 'See the results' : 'Open'}
        <ArrowForwardRoundedIcon sx={{ fontSize: 17 }} className="transition-transform group-hover:translate-x-0.5" />
      </span>
    </Link>
  );
}







// -----------------------------------------------------------
// SupportingStudies
// -----------------------------------------------------------
//
// Published studies that no research area owns: their
// name and where they are shown (or, unknown to
// SUPPORTING_STUDIES, the study's own title) with the load
// date. Nothing renders when there are none.
//
// Used by:
//   - EdgesHome (below)
// -----------------------------------------------------------

function SupportingStudies({ studies }) {

  if (!studies.length) return null;

  return (
    <Panel title="Supporting studies" subtitle="The methods the edges pages rely on" className="mt-6">
      <ul className="m-0 p-0 list-none flex flex-col divide-y divide-gray-100">
        {studies.map((study) => {
          const known = SUPPORTING_STUDIES[study.study];
          return (
            <li key={study.study} className="py-2.5 flex flex-col sm:flex-row sm:items-center gap-1 sm:gap-4">
              <div className="min-w-0 flex-1">
                <div className="text-[14.5px] font-semibold text-gray-900">{known?.title ?? study.title}</div>
                <div className="mt-0.5 text-[13px] text-gray-500">{known?.summary ?? study.study} · published {formatDate(study.loaded_at)}</div>
              </div>
              {known && (
                <Link to={known.path} className="shrink-0 inline-flex items-center gap-1 text-[13px] font-semibold text-primary no-underline hover:underline">
                  {known.where} <ArrowForwardRoundedIcon sx={{ fontSize: 16 }} />
                </Link>
              )}
            </li>
          );
        })}
      </ul>
    </Panel>
  );
}







// -----------------------------------------------------------
// EdgesHome (default export)
// -----------------------------------------------------------
//
// The heading (with how many studies are out) and the index
// of research areas — one panel, a hairline between rows.
//
// Used by:
//   - App.jsx — route /edges
// -----------------------------------------------------------

export default function EdgesHome() {

  const { data, loadingData, error, refetch } = useFetchData(apiUrl('/edges'));
  const published = new Map((data?.studies ?? []).map((study) => [study.study, study]));
  const count = EDGE_SECTIONS.filter((section) => published.has(section.study)).length;
  const supporting = (data?.studies ?? []).filter((study) => !EDGE_SECTIONS.some((section) => section.study === study.study));


  return (
    <AdminPageLayout>
      <PageTitle
        title="Edges"
        subtitle="Research-backed, reproducible inefficiencies in Polymarket prices and traders"
      >
        {data && <StatusChip tone={count ? 'good' : 'info'} label={`Studies published: ${count} of ${EDGE_SECTIONS.length}`} />}
      </PageTitle>

      {error && <QueryError error={error} onRetry={refetch} sx={{ mb: 2 }} />}

      <div className="bg-white rounded-[12px] border border-rule divide-y divide-gray-200 overflow-hidden">
        {EDGE_SECTIONS.map((section) => (
          <SectionCard key={section.key} section={section} published={published.get(section.study)} loading={loadingData} />
        ))}
      </div>

      <SupportingStudies studies={supporting} />
    </AdminPageLayout>
  );
}
