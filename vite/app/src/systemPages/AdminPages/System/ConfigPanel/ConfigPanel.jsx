// -----------------------------------------------------------
//  [*] System — ConfigPanel
//
//  The ingestion configuration, READ-ONLY (overview.config
//  and .database): the RPC endpoints — masked by the API, a
//  key never reaches the browser — the eth_getLogs block
//  step, the reorg margin in confirmations, whether on-chain
//  market discovery runs, plus the database size and the
//  approximate fill count. Changing any of it is an
//  operator task (.env + runUpdateThisStack.sh), which the
//  panel says.
//
//  Split into (root component last):
//
//    blockCount  — a number of blocks with its noun
//    ConfigRow   — one label / value line
//    ConfigPanel — the panel (default export)
//
//  Used by:
//    - System
// -----------------------------------------------------------


import Panel from '@/components/Admin/Widget/Panel';
import StatusChip from '@/components/Other/StatusChip/StatusChip';
import { EMPTY, formatBytes, formatNumber } from '@/utils/format';







// -----------------------------------------------------------
// blockCount
// -----------------------------------------------------------
//
// A number of blocks, grouped, with its noun in the form the
// count wants — singular for exactly one block, plural
// otherwise; a reorg margin of a single confirmation is a
// setting an operator may well choose.
//
// Used by:
//   - ConfigPanel (below) — the block step and the
//     confirmations
// -----------------------------------------------------------

function blockCount(count) {
  return `${formatNumber(count)} ${Number(count) === 1 ? 'block' : 'blocks'}`;
}







// -----------------------------------------------------------
// ConfigRow
// -----------------------------------------------------------
//
// Label left, value right; values wrap (long URLs).
//
// Used by:
//   - ConfigPanel (below)
// -----------------------------------------------------------

function ConfigRow({ label, hint, children }) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-baseline sm:justify-between gap-1 sm:gap-4 py-2.5 border-b border-gray-100 last:border-b-0">
      <div className="shrink-0">
        <div className="text-[13px] text-gray-600">{label}</div>
        {hint && <div className="text-[11px] text-gray-400">{hint}</div>}
      </div>
      <div className="min-w-0 text-sm font-semibold text-gray-900 tabular-nums sm:text-right break-words">{children}</div>
    </div>
  );
}







// -----------------------------------------------------------
// ConfigPanel (default export)
// -----------------------------------------------------------
//
// `overview` is the control overview document.
//
// Used by:
//   - System
// -----------------------------------------------------------

export default function ConfigPanel({ overview, className = '' }) {

  const config = overview?.config;
  const database = overview?.database;

  return (
    <Panel
      title="Configuration"
      subtitle="Read-only — changed in the .env file and by running runUpdateThisStack.sh"
      className={className}
    >
      <ConfigRow label="RPC nodes" hint="Keys hidden">
        {config?.rpc_urls?.length
          ? config.rpc_urls.map((url) => <div key={url} className="font-mono text-[12.5px] font-normal">{url}</div>)
          : EMPTY}
      </ConfigRow>
      <ConfigRow label="Block step" hint="The size of one eth_getLogs request">{config ? blockCount(config.chunk_size) : EMPTY}</ConfigRow>
      <ConfigRow label="Confirmations" hint="The safety margin below the head (reorgs)">{config ? blockCount(config.confirmations) : EMPTY}</ConfigRow>
      <ConfigRow label="On-chain market discovery">
        {config ? (config.discovery_enabled ? <StatusChip tone="good" label="Enabled" size="small" /> : <StatusChip tone="neutral" label="Disabled" size="small" />) : EMPTY}
      </ConfigRow>
      <ConfigRow label="Chain head">{overview?.head_block ? `#${formatNumber(overview.head_block)}` : 'Unknown'}</ConfigRow>
      <ConfigRow label="Database size">{formatBytes(database?.size_bytes)}</ConfigRow>
      <ConfigRow label="Fills (approx.)">{database ? formatNumber(database.trades_estimate) : EMPTY}</ConfigRow>
    </Panel>
  );
}
