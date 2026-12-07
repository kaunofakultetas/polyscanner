// -----------------------------------------------------------
//  [*] Charts — ChartCard
//
//  The container every chart lives in: a Panel with the
//  chart's title, one-line subtitle (what is plotted, in
//  which units) and actions (range presets), an optional
//  one-line TAKEAWAY above the plot (what the reader should
//  see in it — computed from the data by the caller), a
//  fixed-height
//  frame for the plot, an optional note line under it, and
//  the TABLE VIEW — the accessible twin of the chart, one
//  toggle away ("Table" / "Chart"). Tooltips enhance a
//  chart; the table is where every value is reachable
//  without hovering.
//
//  The frame shows one of these states (`status`):
//    ready    — the chart (children)
//    loading  — spinner (first load only)
//    empty    — EmptyState: no data in this window
//    error    — QueryError with retry
//    notReady — EmptyState (pending tone): the analytics
//               aggregates are still bootstrapping
//    pending  — the research placeholder: a dashed frame
//               saying which data it waits for
//
//  `refreshing` fades the chart while a refetch runs — the
//  previous render holds its frame, no skeleton flash, no
//  layout jump. The frame height includes the axis band, so
//  the card never grows a nested scrollbar.
//
//  Split into (root component last):
//
//    ViewToggle    — the chart / table switch
//    PendingFrame  — the dashed research placeholder
//    ChartBody     — the frame's content per status
//    ChartCard     — the card (default export)
//
//  Used by:
//    - MarketCandles, Leaderboard (top-10 chart)
//    - the calibration sections (ReliabilitySection,
//      HorizonScores, LongshotReturns, YesBias,
//      CalibrationTrend, StrategyVerdict)
//    - the crypto up/down sections (ValidationSection,
//      FairValueSection, LatencySection, RuleSection,
//      BiasSection, WalletsSection, FeesSection,
//      IdentifySection, CoverageSection) and UpdownWindow
//    - the signals sections (FreshnessSection,
//      ForecastSection, FlowSection, SkillSection,
//      DecaySection, BacktestSection, RobustnessSection)
//    - the skill sections (FundingSection, LuckSection,
//      PersistenceSection)
//    - the traders sections (ArchetypeSection,
//      MarkoutSection, InsiderSection)
//    - the edges placeholders (Calibration, CryptoUpDown —
//      also its live-windows card, SmartMoney, Signals,
//      TraderTaxonomy)
//    - EfficiencyMonitor — the daily efficiency charts
// -----------------------------------------------------------

import { useState } from 'react';
import { ToggleButton, ToggleButtonGroup, Tooltip } from '@mui/material';
import ShowChartRoundedIcon from '@mui/icons-material/ShowChartRounded';
import TableRowsRoundedIcon from '@mui/icons-material/TableRowsRounded';
import HourglassTopRoundedIcon from '@mui/icons-material/HourglassTopRounded';
import QueryStatsRoundedIcon from '@mui/icons-material/QueryStatsRounded';

import Panel from '@/components/Admin/Widget/Panel';
import DataTable from '@/components/DataTable/DataTable';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import QueryError from '@/components/Other/QueryError/QueryError';







// -----------------------------------------------------------
// ViewToggle
// -----------------------------------------------------------
//
// Two icon buttons: chart / table. Only rendered when the
// card has a table to offer and data to put in it. Named for
// what it switches — a section may put its own "View"
// switch (curve / gap, …) in the same header, and a screen
// reader must tell the two apart.
//
// Used by:
//   - ChartCard (below) — in the header actions
// -----------------------------------------------------------

function ViewToggle({ view, onChange }) {
  return (
    <ToggleButtonGroup
      size="small"
      exclusive
      value={view}
      onChange={(event, next) => next && onChange(next)}
      aria-label="Chart or table"
      sx={{ '& .MuiToggleButton-root': { px: 1, py: 0.25 } }}
    >
      <Tooltip title="Chart">
        <ToggleButton value="chart" aria-label="Chart">
          <ShowChartRoundedIcon sx={{ fontSize: 18 }} />
        </ToggleButton>
      </Tooltip>
      <Tooltip title="Table">
        <ToggleButton value="table" aria-label="Table">
          <TableRowsRoundedIcon sx={{ fontSize: 18 }} />
        </ToggleButton>
      </Tooltip>
    </ToggleButtonGroup>
  );
}







// -----------------------------------------------------------
// PendingFrame
// -----------------------------------------------------------
//
// The placeholder for a chart whose data does not exist yet:
// a dashed frame of the chart's own height with a faint
// sketch icon and the text saying what it waits for — the
// page layout is already final, only the data is missing.
//
// Used by:
//   - ChartBody (below) — status "pending"
// -----------------------------------------------------------

function PendingFrame({ height, title, text }) {
  return (
    <div
      className="w-full rounded-xl border-2 border-dashed border-gray-200 bg-[repeating-linear-gradient(135deg,#fafafa_0,#fafafa_10px,#ffffff_10px,#ffffff_20px)] flex items-center justify-center"
      style={{ height }}
    >
      <EmptyState compact tone="pending" icon={QueryStatsRoundedIcon} title={title ?? 'Waiting for the study\'s data'}>
        {text ?? 'The chart appears once the study publishes its results.'}
      </EmptyState>
    </div>
  );
}







// -----------------------------------------------------------
// ChartBody
// -----------------------------------------------------------
//
// What the fixed-height frame holds for each status; the
// chart itself only for "ready".
//
// Used by:
//   - ChartCard (below)
// -----------------------------------------------------------

function ChartBody({ status, height, emptyTitle, emptyText, notReadyText, pendingTitle, pendingText, error, onRetry, refreshing, children }) {

  if (status === 'pending') {
    return <PendingFrame height={height} title={pendingTitle} text={pendingText} />;
  }

  if (status === 'loading') {
    return <PageLoading minHeight={height} />;
  }

  if (status === 'error') {
    return (
      <div className="flex items-center" style={{ minHeight: height }}>
        <QueryError error={error} onRetry={onRetry} sx={{ width: '100%' }} />
      </div>
    );
  }

  if (status === 'notReady') {
    return (
      <div className="flex items-center justify-center" style={{ minHeight: height }}>
        <EmptyState tone="pending" icon={HourglassTopRoundedIcon} title="The analytics aggregates are still being prepared">
          {notReadyText ?? 'The data appears once the initial aggregate backfill finishes.'}
        </EmptyState>
      </div>
    );
  }

  if (status === 'empty') {
    return (
      <div className="flex items-center justify-center" style={{ minHeight: height }}>
        <EmptyState title={emptyTitle ?? 'No data'}>{emptyText}</EmptyState>
      </div>
    );
  }

  return (
    <div className={`w-full transition-opacity ${refreshing ? 'opacity-50' : ''}`} style={{ height }}>
      {children}
    </div>
  );
}







// -----------------------------------------------------------
// ChartCard (default export)
// -----------------------------------------------------------
//
// Wraps the chart passed as children. `title` and
// `subtitle` head the Panel; `status` (ready unless said
// otherwise) picks what the frame shows and `height` is the
// frame's fixed height; `table` — its columns, rows and
// rowKey — turns on the table view. `actions` sit left of
// the view toggle; `takeaway` is the one-line reading above
// the plot (left out while pending); `note` is a small grey
// line under the frame (caveats, data provenance); `footer`
// any extra node below it. The remaining props — the empty,
// not-ready and pending texts, error, onRetry, refreshing —
// go to the frame.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function ChartCard({
  title,
  subtitle,
  actions,
  status = 'ready',
  height = 280,
  table,
  takeaway,
  note,
  footer,
  className = '',
  children,
  ...bodyProps
}) {

  const [view, setView] = useState('chart');
  const canTable = Boolean(table) && status === 'ready';
  const showTable = canTable && view === 'table';

  const headerActions = (actions || canTable) ? (
    <>
      {actions}
      {canTable && <ViewToggle view={view} onChange={setView} />}
    </>
  ) : null;


  return (
    <Panel title={title} subtitle={subtitle} actions={headerActions} className={className}>

      {takeaway && status !== 'pending' && (
        <p className="m-0 mb-3 border-l-[3px] border-primary/60 pl-2.5 text-[13px] leading-snug font-medium text-gray-800">
          {takeaway}
        </p>
      )}

      {showTable ? (
        <DataTable
          columns={table.columns}
          rows={table.rows}
          rowKey={table.rowKey}
          maxHeight={Math.max(height, 240)}
          dense
          caption={typeof title === 'string' ? title : undefined}
        />
      ) : (
        <ChartBody status={status} height={height} {...bodyProps}>
          {children}
        </ChartBody>
      )}

      {note && <p className="m-0 mt-3 text-xs leading-relaxed text-gray-500">{note}</p>}
      {footer}

    </Panel>
  );
}
