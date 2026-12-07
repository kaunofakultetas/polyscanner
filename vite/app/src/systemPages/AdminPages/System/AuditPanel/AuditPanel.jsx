// -----------------------------------------------------------
//  [*] System — AuditPanel
//
//  The audit log — every control POST (successful or not)
//  and every login / logout, newest first:
//
//    GET /django/api/control/audit?limit=50
//
//  Each row: when, who, the action (its label + the machine
//  name), its parameters as compact key=value text, and the
//  result — a failure shows the backend's reason and tints
//  the row.
//
//  Split into (root component last):
//
//    paramsText — an action's parameters as key=value text
//    COLUMNS    — the table columns
//    AuditPanel — the panel (default export)
//
//  Used by:
//    - System
// -----------------------------------------------------------

import CheckRoundedIcon from '@mui/icons-material/CheckRounded';
import CloseRoundedIcon from '@mui/icons-material/CloseRounded';

import Panel from '@/components/Admin/Widget/Panel';
import DataTable from '@/components/DataTable/DataTable';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import QueryError from '@/components/Other/QueryError/QueryError';
import { AUDIT_ACTIONS } from '@/utils/constants';
import { EMPTY } from '@/utils/format';
import { LOCAL_TIME_ZONE, formatDateTime, formatRelative } from '@/utils/timestamps';


// The audit columns; paramsText is hoisted (function
// declaration), so the table can live up here with the data
const COLUMNS = [
  {
    key: 'at',
    label: 'Time',
    headerTitle: `Local time (${LOCAL_TIME_ZONE})`,
    render: (entry) => <span title={formatRelative(entry.at)}>{formatDateTime(entry.at, { seconds: true })}</span>,
  },
  { key: 'user', label: 'User', render: (entry) => <span className="text-gray-700">{entry.user || EMPTY}</span> },
  {
    key: 'action',
    label: 'Action',
    render: (entry) => (
      <span>
        <span className="font-medium text-gray-900">{AUDIT_ACTIONS[entry.action] ?? entry.action}</span>
        <span className="ml-1.5 font-mono text-[11px] text-gray-400">{entry.action}</span>
      </span>
    ),
  },
  {
    key: 'params',
    label: 'Parameters',
    wrap: true,
    render: (entry) => <span className="font-mono text-[12px] text-gray-600">{paramsText(entry.params)}</span>,
  },
  {
    key: 'ok',
    label: 'Result',
    wrap: true,
    render: (entry) => (entry.ok
      ? <span className="inline-flex items-center gap-1 text-good-ink font-semibold"><CheckRoundedIcon sx={{ fontSize: 16 }} />Succeeded</span>
      : (
        <span className="inline-flex items-start gap-1 text-bad-ink font-semibold">
          <CloseRoundedIcon sx={{ fontSize: 16 }} className="mt-px" />
          <span>Failed{entry.detail && <span className="font-normal text-gray-600"> — {entry.detail}</span>}</span>
        </span>
      )),
  },
];







// -----------------------------------------------------------
// paramsText
// -----------------------------------------------------------
//
// An action's parameter object as "key=value" pairs (nested
// values as JSON); empty → "—".
//
// Used by:
//   - COLUMNS (above) — the "Parameters" cell
// -----------------------------------------------------------

function paramsText(params) {

  const entries = params && typeof params === 'object' ? Object.entries(params) : [];
  if (!entries.length) return EMPTY;
  return entries.map(([key, value]) => `${key}=${typeof value === 'object' ? JSON.stringify(value) : String(value)}`).join(', ');
}







// -----------------------------------------------------------
// AuditPanel (default export)
// -----------------------------------------------------------
//
// `audit` is the page's useFetchData of the log.
//
// Used by:
//   - System
// -----------------------------------------------------------

export default function AuditPanel({ audit }) {

  // Only an object answer carries the entries list — on a
  // list answer `.entries` is Array.prototype.entries, a
  // function the table cannot draw, so anything but a list
  // there draws the empty table
  const rows = Array.isArray(audit.data?.entries) ? audit.data.entries : [];

  return (
    <Panel title="Audit log" subtitle="Every control action and sign-in">
      {audit.error && !audit.data && <QueryError error={audit.error} onRetry={audit.refetch} />}
      {audit.loadingData && !audit.data ? (
        <PageLoading minHeight={160} />
      ) : (
        <DataTable
          columns={COLUMNS}
          rows={rows}
          rowKey={(entry, index) => `${entry.at}:${entry.action}:${index}`}
          dense
          maxHeight={480}
          rowClassName={(entry) => (entry.ok ? '' : 'bg-bad-soft/50')}
          empty={<EmptyState compact title="No records">No actions yet.</EmptyState>}
        />
      )}
    </Panel>
  );
}
