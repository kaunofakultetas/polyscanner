// -----------------------------------------------------------
//  [*] Admin — Leaderboard (route /leaderboard)
//
//  Wallets ranked by a metric, best first:
//
//    GET /django/api/leaderboard?metric&min_markets&category
//                               &archetype&tier&limit
//
//  Metric switch: PnL (resolved markets), ROI, volume, one
//  of the two skill scores or one of the two informedness
//  scores (each outside / inside crypto up/down — the score
//  rankings leave out wallets under $10k of turnover);
//  filters: the wallet's top category, its archetype, the
//  skill tier (Top 1% / Top 5% / Bottom 5% — of the
//  metric's domain: the up/down tier when ranking by an
//  up/down score), the minimum number of RESOLVED markets
//  (the sample every result metric stands on — default 20,
//  the API's) and how many wallets to list. All of it lives
//  in the URL, like the markets list. Skill cells carry the
//  wallet's tier chip. The informedness scores stay null
//  until the markout history is folded in (about a day) —
//  their empty ranking says so. PnL and ROI are net of the
//  on-chain fees (the footnote).
//
//  Above the table, the top ten as horizontal bars of the
//  chosen metric (diverging blue / red for PnL and ROI,
//  which can be negative) — with its own table view.
//
//  The ranking is published by the nightly wallet-stats
//  rebuild: until its first run (always while the analytics
//  aggregates bootstrap) the API answers ready: false with
//  an empty list, and the page explains that instead of
//  showing an empty table.
//
//  Split into (root component last):
//
//    LIMITS / MEDAL_CLASSES — list sizes, top-3 badge colors
//    TIERS                  — the tier filter options
//    readFilters            — URL query → filter values
//    useLeaderboardFilters  — the URL-backed filter state
//    metricText             — a row's metric, formatted
//    RankBadge              — place number, medal for top 3
//    leaderboardColumns     — the grid columns
//    MinMarketsField        — the debounced number input
//    FiltersBar             — metric + filters row
//    TopChart               — the top-10 bar chart card
//    Leaderboard            — the page itself (default export)
// -----------------------------------------------------------

import { useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Autocomplete, Button, MenuItem, TextField, ToggleButton, ToggleButtonGroup } from '@mui/material';
import { DataGrid } from '@mui/x-data-grid';
import HourglassTopRoundedIcon from '@mui/icons-material/HourglassTopRounded';
import SearchOffRoundedIcon from '@mui/icons-material/SearchOffRounded';

import AdminPageLayout from '@/systemPages/AdminPages/AdminPageLayout';
import Panel from '@/components/Admin/Widget/Panel';
import BarChart from '@/components/Charts/BarChart/BarChart';
import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import GridEmptyOverlay from '@/components/DatagridCustomComponents/GridEmptyOverlay';
import { GRID_SX } from '@/components/DatagridCustomComponents/gridStyles';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import HexId from '@/components/Other/HexId/HexId';
import PageTitle from '@/components/Other/PageTitle/PageTitle';
import QueryError from '@/components/Other/QueryError/QueryError';
import SignedValue from '@/components/Other/SignedValue/SignedValue';
import SkillTierChip from '@/components/Other/SkillTierChip/SkillTierChip';
import ArchetypeChip from '@/components/Other/ArchetypeChip/ArchetypeChip';
import useFetchData from '@/hooks/useFetchData';
import { apiUrl } from '@/utils/api';
import { ARCHETYPES, CATEGORIES, LEADERBOARD_METRICS, PNL_FEE_NOTE, archetypeLabel, categoryLabel } from '@/utils/constants';
import { EMPTY, formatNumber, formatPercent, formatScore, formatUsd, shortHex } from '@/utils/format';
import { formatDateTime, formatRelative } from '@/utils/timestamps';


// How many wallets the list can show (the API caps at 500)
const LIMITS = [50, 100, 200, 500];

// Medal tints for places 1–3 (the house leaderboard look)
const MEDAL_CLASSES = {
  1: 'bg-amber-100 text-amber-700 border-amber-300',
  2: 'bg-slate-100 text-slate-600 border-slate-300',
  3: 'bg-orange-100 text-orange-700 border-orange-300',
};

// The skill-tier filter (the API's ?tier=; top1 ⊂ top)
const TIERS = [
  { value: '', label: 'All tiers' },
  { value: 'top1', label: 'Top 1%' },
  { value: 'top', label: 'Top 5%' },
  { value: 'bot', label: 'Bottom 5%' },
];







// -----------------------------------------------------------
// readFilters
// -----------------------------------------------------------
//
// The URL query read into the filter values — metric,
// category, archetype, tier, minMarkets and limit — with the
// API's defaults, which also stand in for a metric,
// category, tier, minimum or list size the page does not
// offer (a stale or hand-edited link the API would refuse).
// The archetype is free text, as in its field.
//
// Used by:
//   - useLeaderboardFilters (below)
// -----------------------------------------------------------

function readFilters(params) {

  const metric = params.get('metric');
  const category = (params.get('category') ?? '').trim().toLowerCase();
  const minMarkets = Number(params.get('min'));
  const limit = Number(params.get('limit'));

  return {
    metric: LEADERBOARD_METRICS.some((m) => m.value === metric) ? metric : 'pnl',
    category: CATEGORIES.some((c) => c.value === category) ? category : '',
    archetype: params.get('archetype') ?? '',
    tier: TIERS.some((t) => t.value === params.get('tier')) ? params.get('tier') : '',
    minMarkets: params.has('min') && Number.isInteger(minMarkets) && minMarkets >= 0 ? minMarkets : 20,
    limit: LIMITS.includes(limit) ? limit : 100,
  };
}







// -----------------------------------------------------------
// useLeaderboardFilters
// -----------------------------------------------------------
//
// The filter state in the URL, plus setFilters, which merges
// in a patch of changed filters. The merge starts from the
// CURRENT query, kept in a ref after every render:
// react-router's functional setParams would hand it the
// query of the render that created the caller, and the
// debounced minimum, committing 500 ms after the keystroke
// that armed it, would undo a choice made in between.
//
// Used by:
//   - Leaderboard (below)
// -----------------------------------------------------------

function useLeaderboardFilters() {

  const [params, setParams] = useSearchParams();
  const filters = readFilters(params);


  // The query of the latest render — a setFilters handed out
  // renders ago (the debounced minimum's) still merges into it
  const latestParams = useRef(params);
  useEffect(() => {
    latestParams.current = params;
  }, [params]);


  const setFilters = (patch) => {
    const next = { ...readFilters(latestParams.current), ...patch };
    const query = {};
    if (next.metric !== 'pnl') query.metric = next.metric;
    if (next.category) query.category = next.category;
    if (next.archetype) query.archetype = next.archetype;
    if (next.tier) query.tier = next.tier;
    if (next.minMarkets !== 20) query.min = String(next.minMarkets);
    if (next.limit !== 100) query.limit = String(next.limit);
    setParams(query, { replace: true });
  };


  return { filters, setFilters };
}







// -----------------------------------------------------------
// metricText
// -----------------------------------------------------------
//
// A row's value of a metric as plain text (the chart's
// ticks, labels and table view).
//
// Used by:
//   - TopChart (below)
// -----------------------------------------------------------

function metricText(metric, value) {

  if (metric.kind === 'usd') return formatUsd(value);
  if (metric.kind === 'percent') return formatPercent(value);
  return formatScore(value);
}







// -----------------------------------------------------------
// RankBadge
// -----------------------------------------------------------
//
// The wallet's place: a tinted medal circle for 1–3, a plain
// grey number for everyone else.
//
// Used by:
//   - leaderboardColumns (below)
// -----------------------------------------------------------

function RankBadge({ place }) {

  if (MEDAL_CLASSES[place]) {
    return (
      <span className={`inline-flex items-center justify-center w-7 h-7 rounded-full border text-[13px] font-bold ${MEDAL_CLASSES[place]}`}>
        {place}
      </span>
    );
  }

  return <span className="inline-block w-7 text-center text-gray-400 font-semibold">{place}</span>;
}







// -----------------------------------------------------------
// leaderboardColumns
// -----------------------------------------------------------
//
// The grid columns; the ranked metric's column is tinted and
// moved next to the wallet, so the ranked value is on screen
// without scrolling (the score columns sit far right).
// Client-side sorting is allowed — the rank column keeps the
// API's order visible.
//
// Used by:
//   - Leaderboard (below)
// -----------------------------------------------------------

function leaderboardColumns(metricField) {

  const highlight = (field) => (field === metricField ? 'bg-[rgba(123,0,63,0.045)]' : '');

  const columns = [
    { field: 'rank', headerName: '#', width: 64, renderCell: (params) => <RankBadge place={params.value} /> },
    {
      field: 'address',
      headerName: 'Wallet',
      minWidth: 130,
      flex: 1,
      sortable: false,
      renderCell: (params) => <HexId value={params.value} to={`/wallets/${params.value}`} />,
    },
    {
      field: 'pnl_resolved',
      headerName: 'PnL',
      width: 110,
      align: 'right',
      headerAlign: 'right',
      cellClassName: highlight('pnl_resolved'),
      renderCell: (params) => <SignedValue value={params.value} />,
    },
    {
      field: 'roi',
      headerName: 'ROI',
      width: 90,
      align: 'right',
      headerAlign: 'right',
      cellClassName: highlight('roi'),
      renderCell: (params) => <SignedValue value={params.value} format="percent" />,
    },
    { field: 'win_rate', headerName: 'Win rate', width: 100, align: 'right', headerAlign: 'right', valueFormatter: (value) => formatPercent(value) },
    {
      field: 'usd_vol',
      headerName: 'Volume',
      width: 100,
      align: 'right',
      headerAlign: 'right',
      cellClassName: highlight('usd_vol'),
      valueFormatter: (value) => formatUsd(value),
    },
    {
      field: 'n_resolved',
      headerName: 'Resolved',
      description: 'Number of resolved markets; the number of all markets on hover',
      width: 100,
      align: 'right',
      headerAlign: 'right',
      renderCell: (params) => <span title={`Markets in total: ${formatNumber(params.row.n_markets)}`}>{formatNumber(params.value)}</span>,
    },
    { field: 'archetype', headerName: 'Archetype', width: 180, renderCell: (params) => <ArchetypeChip archetype={params.value} empty /> },
    { field: 'top_category', headerName: 'Category', width: 130, valueFormatter: (value) => categoryLabel(value) ?? EMPTY },
    {
      field: 'skill_score',
      headerName: 'Skill',
      description: 'Skill t-statistic and tier (outside crypto Up/Down markets)',
      width: 150,
      align: 'right',
      headerAlign: 'right',
      cellClassName: highlight('skill_score'),
      renderCell: (params) => (
        <span className="inline-flex items-center gap-1.5">
          <SkillTierChip tier={params.row.skill_tier} />
          {formatScore(params.value)}
        </span>
      ),
    },
    {
      field: 'skill_score_ud',
      headerName: 'Skill (crypto)',
      description: 'Skill t-statistic and tier in crypto Up/Down markets',
      width: 170,
      align: 'right',
      headerAlign: 'right',
      cellClassName: highlight('skill_score_ud'),
      renderCell: (params) => (
        <span className="inline-flex items-center gap-1.5">
          <SkillTierChip tier={params.row.skill_tier_ud} />
          {formatScore(params.value)}
        </span>
      ),
    },
    {
      field: 'informed_score',
      headerName: 'Informed',
      description: 'Informedness t-statistic: the +1 h taker markout outside crypto Up/Down markets',
      width: 130,
      align: 'right',
      headerAlign: 'right',
      cellClassName: highlight('informed_score'),
      valueFormatter: (value) => formatScore(value),
    },
    {
      field: 'informed_score_ud',
      headerName: 'Informed (crypto)',
      description: 'Informedness t-statistic in crypto Up/Down markets',
      width: 170,
      align: 'right',
      headerAlign: 'right',
      cellClassName: highlight('informed_score_ud'),
      valueFormatter: (value) => formatScore(value),
    },
    {
      field: 'last_at',
      headerName: 'Last',
      description: 'Last trade',
      width: 120,
      renderCell: (params) => <span title={formatDateTime(params.value)}>{formatRelative(params.value)}</span>,
    },
  ];


  // The ranked column right after rank + wallet
  const ranked = columns.findIndex((column) => column.field === metricField);
  if (ranked > 2) columns.splice(2, 0, ...columns.splice(ranked, 1));
  return columns;
}







// -----------------------------------------------------------
// MinMarketsField
// -----------------------------------------------------------
//
// The "Min. resolved markets" number input: commits 500 ms
// after the last keystroke, only whole numbers ≥ 0.
//
// Used by:
//   - FiltersBar (below)
// -----------------------------------------------------------

function MinMarketsField({ value, onCommit }) {

  const [text, setText] = useState(String(value));


  // Follow the URL when it changes from outside
  useEffect(() => {
    setText(String(value));
  }, [value]);


  // Debounced commit of a valid number
  useEffect(() => {
    const number = Number(text);
    if (text === '' || !Number.isInteger(number) || number < 0 || number === value) return undefined;
    const timer = setTimeout(() => onCommit(number), 500);
    return () => clearTimeout(timer);
  }, [text]);


  return (
    <TextField
      size="small"
      type="number"
      label="Min. resolved markets"
      value={text}
      onChange={(event) => setText(event.target.value)}
      slotProps={{ htmlInput: { min: 0, step: 1 } }}
      sx={{ width: 170 }}
    />
  );
}







// -----------------------------------------------------------
// FiltersBar
// -----------------------------------------------------------
//
// One row above the content: the metric switch, then the
// category, archetype (suggestions + free text), skill tier,
// min markets and list size.
//
// Used by:
//   - Leaderboard (below)
// -----------------------------------------------------------

function FiltersBar({ filters, setFilters }) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      <ToggleButtonGroup
        size="small"
        exclusive
        value={filters.metric}
        onChange={(event, metric) => metric && setFilters({ metric })}
        aria-label="Metric"
        sx={{ minHeight: 40, flexWrap: 'wrap', maxWidth: '100%' }}
      >
        {LEADERBOARD_METRICS.map((metric) => (
          <ToggleButton key={metric.value} value={metric.value} sx={{ px: 1.75 }}>{metric.label}</ToggleButton>
        ))}
      </ToggleButtonGroup>

      <TextField
        select
        size="small"
        label="Category"
        value={filters.category}
        onChange={(event) => setFilters({ category: event.target.value })}
        slotProps={{ select: { displayEmpty: true }, inputLabel: { shrink: true } }}
        sx={{ width: 200 }}
      >
        <MenuItem value="">All categories</MenuItem>
        {CATEGORIES.map((c) => <MenuItem key={c.value} value={c.value}>{c.label}</MenuItem>)}
      </TextField>

      <Autocomplete
        freeSolo
        size="small"
        options={ARCHETYPES.map((a) => a.value)}
        getOptionLabel={(option) => archetypeLabel(option) ?? ''}
        value={filters.archetype || null}
        onChange={(event, value) => setFilters({ archetype: value ? String(value).trim().toLowerCase().replaceAll(' ', '_') : '' })}
        renderInput={(params) => <TextField {...params} label="Archetype" placeholder="All" />}
        clearText="Clear"
        sx={{ width: 230 }}
      />

      <TextField
        select
        size="small"
        label="Skill tier"
        value={filters.tier}
        onChange={(event) => setFilters({ tier: event.target.value })}
        slotProps={{ select: { displayEmpty: true }, inputLabel: { shrink: true } }}
        sx={{ width: 170 }}
      >
        {TIERS.map((tier) => <MenuItem key={tier.value} value={tier.value}>{tier.label}</MenuItem>)}
      </TextField>

      <MinMarketsField value={filters.minMarkets} onCommit={(minMarkets) => setFilters({ minMarkets })} />

      <TextField
        select
        size="small"
        label="Show"
        value={filters.limit}
        onChange={(event) => setFilters({ limit: Number(event.target.value) })}
        sx={{ width: 120 }}
      >
        {LIMITS.map((limit) => <MenuItem key={limit} value={limit}>{limit}</MenuItem>)}
      </TextField>
    </div>
  );
}







// -----------------------------------------------------------
// TopChart
// -----------------------------------------------------------
//
// The top ten wallets as horizontal bars of the ranked
// metric (short addresses as labels), with a table view.
//
// Used by:
//   - Leaderboard (below)
// -----------------------------------------------------------

function TopChart({ rows, metric, refreshing }) {

  const top = rows.slice(0, 10).map((row) => ({
    label: shortHex(row.address),
    address: row.address,
    value: row[metric.field],
  })).filter((row) => row.value !== null && row.value !== undefined);

  // PnL and ROI can be negative — bars diverge around zero
  const signed = metric.value === 'pnl' || metric.value === 'roi';

  return (
    <ChartCard
      title={`Top 10 by ${metric.by}`}
      subtitle="With the chosen filters"
      height={Math.max(220, top.length * 30 + 30)}
      status={top.length ? 'ready' : 'empty'}
      refreshing={refreshing}
      emptyText="Nothing to compare."
      table={{
        rowKey: (row) => row.address,
        rows: top,
        columns: [
          { key: 'label', label: 'Wallet', render: (row) => <HexId value={row.address} to={`/wallets/${row.address}`} /> },
          { key: 'value', label: metric.label, align: 'right', render: (row) => metricText(metric, row.value) },
        ],
      }}
    >
      <BarChart
        data={top}
        categoryKey="label"
        series={[{ key: 'value', name: metric.label }]}
        orientation="horizontal"
        diverging={signed}
        valueFormat={(value) => metricText(metric, value)}
        categoryWidth={96}
      />
    </ChartCard>
  );
}







// -----------------------------------------------------------
// Leaderboard (default export)
// -----------------------------------------------------------
//
// The heading (with when the ranking was computed), the
// filters, then either the not-ready explanation or the
// chart + grid; a row opens the wallet.
//
// Used by:
//   - App.jsx — route /leaderboard
// -----------------------------------------------------------

export default function Leaderboard() {

  const navigate = useNavigate();
  const { filters, setFilters } = useLeaderboardFilters();
  const metric = LEADERBOARD_METRICS.find((m) => m.value === filters.metric);
  const columns = useMemo(() => leaderboardColumns(metric.field), [metric.field]);

  const { data, loadingData, error, refetch } = useFetchData(apiUrl('/leaderboard', {
    metric: filters.metric,
    min_markets: filters.minMarkets,
    category: filters.category || null,
    archetype: filters.archetype || null,
    tier: filters.tier || null,
    limit: filters.limit,
  }));


  const rows = data?.wallets ?? [];
  const notReady = data?.ready === false;

  // A row the API sent without an address still needs an id of
  // its own — the grid throws on a row without one and the
  // whole page goes blank — so it falls back to its place in
  // the list
  const rowId = (row) => row.address ?? `row-${rows.indexOf(row)}`;

  const emptyText = metric.pending
    ? 'The informedness scores are still being computed: they appear once the whole markout history is folded in (about a day).'
    : 'No wallet matches the chosen filters — lower the minimum number of markets or change the filters.';


  return (
    <AdminPageLayout>
      <PageTitle
        title="Leaderboard"
        subtitle="Wallets ranked by their results in resolved markets"
      >
        {data?.computed_at && <span className="text-xs text-gray-500">Computed {formatDateTime(data.computed_at)}</span>}
      </PageTitle>

      <div className="flex flex-col gap-3">
        <FiltersBar filters={filters} setFilters={setFilters} />

        {error && <QueryError error={error} onRetry={refetch} />}

        {notReady ? (
          <Panel>
            <EmptyState
              tone="pending"
              icon={HourglassTopRoundedIcon}
              title="The leaderboard is not ready yet"
              action={<Button component={Link} to="/system" variant="outlined">See the jobs</Button>}
            >
              The ranking is published by the nightly wallet-stats rebuild (the rebuild_wallet_stats job),
              which starts once the analytics aggregates are ready. The first rebuild has not run yet.
            </EmptyState>
          </Panel>
        ) : (
          <>
            {rows.length > 0 && <TopChart rows={rows} metric={metric} refreshing={loadingData} />}

            <Panel flush>
              <DataGrid
                rows={rows}
                columns={columns}
                getRowId={rowId}
                rowHeight={46}
                columnHeaderHeight={44}
                loading={loadingData}
                disableColumnMenu
                disableRowSelectionOnClick
                pageSizeOptions={[50]}
                initialState={{ pagination: { paginationModel: { pageSize: 50 } } }}
                onRowClick={(params) => navigate(`/wallets/${params.row.address}`)}
                slots={{ noRowsOverlay: GridEmptyOverlay }}
                slotProps={{
                  noRowsOverlay: metric.pending
                    ? { title: 'No scores yet', text: emptyText, icon: HourglassTopRoundedIcon, tone: 'pending' }
                    : { title: 'No wallets found', text: emptyText, icon: SearchOffRoundedIcon },
                  loadingOverlay: { variant: 'linear-progress', noRowsVariant: 'linear-progress' },
                }}
                sx={{ ...GRID_SX, height: rows.length ? `min(${44 + rows.length * 46 + 56}px, max(480px, calc(100vh - 330px)))` : 320, borderRadius: '12px' }}
              />
            </Panel>
            <p className="m-0 px-1 text-xs leading-relaxed text-gray-500">
              {PNL_FEE_NOTE} The score rankings (skill and informedness) leave out wallets with less than $10k of volume.
            </p>
          </>
        )}
      </div>
    </AdminPageLayout>
  );
}
