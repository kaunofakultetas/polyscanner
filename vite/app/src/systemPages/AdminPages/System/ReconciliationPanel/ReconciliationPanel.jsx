// -----------------------------------------------------------
//  [*] System — ReconciliationPanel
//
//  The newest ten reconciliation runs (overview
//  .reconciliation): random processed block windows
//  re-fetched from the RPC and diffed against the trades
//  table event by event, plus a ledger-gap check. A run is
//  green when nothing was missing, nothing extra and the
//  ledger had no holes; red rows carry the counts.
//
//  Used by:
//    - System
// -----------------------------------------------------------


import Panel from '@/components/Admin/Widget/Panel';
import DataTable from '@/components/DataTable/DataTable';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import StatusChip from '@/components/Other/StatusChip/StatusChip';
import { formatNumber } from '@/utils/format';
import { formatDateTime, formatRelative } from '@/utils/timestamps';


// The history columns — counts that should be zero turn red
// when they are not
const COLUMNS = [
  {
    key: 'checked_at',
    label: 'Time',
    render: (check) => <span title={formatRelative(check.checked_at)}>{formatDateTime(check.checked_at)}</span>,
  },
  {
    key: 'ok',
    label: 'Result',
    render: (check) => (check.ok
      ? <StatusChip tone="good" label="Matches" size="small" />
      : <StatusChip tone="bad" label="Mismatches" size="small" />),
  },
  { key: 'windows', label: 'Windows', align: 'right', render: (check) => formatNumber(check.windows) },
  { key: 'events_chain', label: 'Chain events', align: 'right', render: (check) => formatNumber(check.events_chain) },
  {
    key: 'missing',
    label: 'Missing',
    align: 'right',
    render: (check) => <span className={check.missing ? 'font-semibold text-bad-ink' : ''}>{formatNumber(check.missing)}</span>,
  },
  {
    key: 'extra',
    label: 'Extra',
    align: 'right',
    render: (check) => <span className={check.extra ? 'font-semibold text-bad-ink' : ''}>{formatNumber(check.extra)}</span>,
  },
  {
    key: 'ledger_holes',
    label: 'Ledger gaps',
    align: 'right',
    headerTitle: 'Gaps in the segment ledger (unprocessed block ranges)',
    render: (check) => {
      const holes = check.ledger_holes?.length ?? 0;
      return <span className={holes ? 'font-semibold text-bad-ink' : ''} title={holes ? JSON.stringify(check.ledger_holes) : undefined}>{formatNumber(holes)}</span>;
    },
  },
];







// -----------------------------------------------------------
// ReconciliationPanel (default export)
// -----------------------------------------------------------
//
// `checks` is overview.reconciliation (newest first).
//
// Used by:
//   - System
// -----------------------------------------------------------

export default function ReconciliationPanel({ checks, className = '' }) {
  return (
    <Panel
      title="Reconciliation history"
      subtitle="Chain windows fetched again from the RPC and compared event by event"
      className={className}
    >
      <DataTable
        columns={COLUMNS}
        rows={checks ?? []}
        rowKey={(check) => check.checked_at}
        dense
        rowClassName={(check) => (check.ok ? '' : 'bg-bad-soft/50')}
        empty={<EmptyState compact title="No reconciliations yet">The first one runs with the daily schedule, or when started by hand.</EmptyState>}
      />
    </Panel>
  );
}
