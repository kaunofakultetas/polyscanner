// -----------------------------------------------------------
//  [*] CryptoUpDown — WalletsSection
//
//  Q4: who makes and who loses money in the up/down markets?
//
//    q4_rank_buckets  — wallets grouped by volume rank (top 10,
//                       11–100, …, the > 10,000 tail) over the
//                       whole sample: PnL after the modelled
//                       taker fees as diverging bars, with the
//                       maker share and gross PnL in the table
//    q4_concentration — the share of wallet volume held by the
//                       top 10 / 100 / 1,000 wallets per horizon
//                       (and pooled, "ALL") for the page period
//    q4_role_pnl      — gross return per $ of the maker and the
//                       taker side per horizon: what makers earn
//                       takers pay, before fees
//    q4_top_wallets   — the named wallets: 50 by volume, 25 best
//                       and 25 worst by PnL (the `list` column),
//                       each linked to its wallet page
//
//  Wallet PnL is gross unless a column says "After fees" —
//  fees are modelled, and SELL-side / 1d fees are assumed.
//
//  Split into (root component last):
//
//    RANK_LABELS    — the volume-rank buckets' labels
//    WALLET_LISTS   — the three q4_top_wallets lists
//    HORIZON_ORDER  — concentration / role categories in order
//    LATE_CERTAINTY — the study's late-certainty threshold
//    NEAR_ZERO      — a role return treated as "about zero"
//    pct            — a return per $ as a signed percent
//    readRoles      — the maker / taker takeaway
//    WalletsTable   — the named-wallets panel
//    WalletsSection — the section (default export)
//
//  Used by:
//    - CryptoUpDown
// -----------------------------------------------------------

import { useMemo, useState } from 'react';
import { ToggleButton, ToggleButtonGroup } from '@mui/material';

import Panel from '@/components/Admin/Widget/Panel';
import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import BarChart from '@/components/Charts/BarChart/BarChart';
import DataTable from '@/components/DataTable/DataTable';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import HexId from '@/components/Other/HexId/HexId';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import QueryError from '@/components/Other/QueryError/QueryError';
import SignedValue from '@/components/Other/SignedValue/SignedValue';
import useResultTable from '@/hooks/useResultTable';
import { formatNumber, formatPercent, formatSignedUsd, formatUsd, isMissing } from '@/utils/format';
import { horizonLabel } from '../../edgeLabels';
import { periodLabel } from '../cryptoStats';


// Volume-rank buckets as the table names them
const RANK_LABELS = {
  '1-10': 'Top 10',
  '11-100': '11–100',
  '101-1000': '101–1,000',
  '1001-10000': '1,001–10,000',
  '10001-max': '> 10,000',
};

// The named-wallet lists of q4_top_wallets
const WALLET_LISTS = [
  { value: 'top_volume', label: 'Largest volume' },
  { value: 'top_pnl', label: 'Largest profit' },
  { value: 'bottom_pnl', label: 'Largest loss' },
];

// Horizons in reading order; "ALL" (pooled) last
const HORIZON_ORDER = ['5m', '15m', '1h', '4h', '1d', 'ALL'];

// A late-certainty bot puts ≥ 90 % of its volume at p ≤ 0.1
// or ≥ 0.9 (the study's definition, share_extreme)
const LATE_CERTAINTY = 0.9;

// Below 0.05 % per $ a side's return counts as about zero
const NEAR_ZERO = 0.0005;







// -----------------------------------------------------------
// pct
// -----------------------------------------------------------
//
// A return per $ as a signed percent with two decimals —
// maker / taker returns are fractions of a percent.
//
// Used by:
//   - WalletsSection (below) — the role chart
// -----------------------------------------------------------

function pct(value) {
  return formatPercent(value, { digits: 2, signed: true });
}







// -----------------------------------------------------------
// readRoles
// -----------------------------------------------------------
//
// One horizon's maker and taker returns as a sentence, the
// verdict read from the signs (TEST is not exactly zero-sum:
// markets still open at the cutover are left out).
//
// Used by:
//   - WalletsSection (below) — the role takeaway
// -----------------------------------------------------------

function readRoles(row) {

  const near = (value) => Math.abs(value) < NEAR_ZERO;
  let verdict = 'both sides share the same sign';
  if (near(row.maker) && near(row.taker)) verdict = 'both sides near zero';
  else if (row.maker > 0 && row.taker < 0) verdict = "makers earn at the takers' expense";
  else if (row.maker < 0 && row.taker > 0) verdict = 'the takers won on this horizon';

  return `${row.label}: makers ${pct(row.maker)} per $1 (${formatSignedUsd(row.makerPnl)}), takers ${pct(row.taker)} (${formatSignedUsd(row.takerPnl)}) — ${verdict}.`;
}







// -----------------------------------------------------------
// WalletsTable
// -----------------------------------------------------------
//
// The q4_top_wallets rows of one list, in the table's order,
// with PnL (gross, its CI, after fees), maker share, the
// share of volume at extreme prices (a "Late certainty" tag
// from LATE_CERTAINTY up) and the pick-off share of the
// taker volume. Each address opens its wallet page.
//
// Used by:
//   - WalletsSection (below)
// -----------------------------------------------------------

function WalletsTable({ table }) {

  const [list, setList] = useState('top_volume');
  const rows = table.rows.filter((row) => row.list === list);

  const columns = [
    { key: 'rank', label: '#', align: 'right', render: (row, index) => index + 1 },
    { key: 'address', label: 'Wallet', render: (row) => <HexId value={row.address} to={`/wallets/${row.address}`} /> },
    { key: 'usd_vol', label: 'Volume', align: 'right', render: (row) => formatUsd(row.usd_vol) },
    { key: 'vol_rank', label: 'Rank', align: 'right', headerTitle: 'Rank by volume', render: (row) => formatNumber(row.vol_rank) },
    { key: 'n_markets', label: 'Markets', align: 'right', render: (row) => formatNumber(row.n_markets) },
    { key: 'maker_share', label: 'Maker share', align: 'right', render: (row) => formatPercent(row.maker_share, { digits: 0 }) },
    {
      key: 'pnl',
      label: 'Gross PnL',
      align: 'right',
      render: (row) => (
        <span className="inline-flex flex-col items-end leading-tight">
          <SignedValue value={row.pnl} />
          {!isMissing(row.pnl_lo) && <span className="text-[11px] text-gray-500">[{formatSignedUsd(row.pnl_lo)}, {formatSignedUsd(row.pnl_hi)}]</span>}
        </span>
      ),
    },
    { key: 'pnl_net', label: 'After fees', align: 'right', render: (row) => <SignedValue value={row.pnl_net} /> },
    { key: 'pnl_per_usd', label: 'Per $1', align: 'right', render: (row) => <SignedValue value={row.pnl_per_usd} format="percent" /> },
    {
      key: 'share_extreme',
      label: 'Extreme prices',
      align: 'right',
      headerTitle: 'Share of volume at prices ≤ 0.1 or ≥ 0.9',
      render: (row) => (
        <span className="inline-flex items-center justify-end gap-1.5">
          {row.share_extreme >= LATE_CERTAINTY && <span className="rounded-full bg-gray-100 px-1.5 py-px text-[10.5px] font-medium text-gray-600">Late certainty</span>}
          {formatPercent(row.share_extreme, { digits: 0 })}
        </span>
      ),
    },
    { key: 'share_pickoff_of_taker', label: 'Pick-off', align: 'right', headerTitle: 'Stale-quote share of the taker volume', render: (row) => formatPercent(row.share_pickoff_of_taker, { digits: 1 }) },
  ];

  return (
    <Panel
      title="Wallets"
      subtitle="Whole period · gross PnL with 95% CI and after the modeled taker fees"
      actions={(
        <ToggleButtonGroup size="small" exclusive value={list} onChange={(event, next) => next && setList(next)} aria-label="List">
          {WALLET_LISTS.map((option) => <ToggleButton key={option.value} value={option.value} sx={{ px: 1.25, py: 0.4, fontSize: 12.5 }}>{option.label}</ToggleButton>)}
        </ToggleButtonGroup>
      )}
      flush
    >
      {table.loading && <PageLoading label="Loading the wallets…" minHeight={200} />}
      {!table.loading && table.error && <QueryError error={table.error} onRetry={table.refetch} sx={{ m: 2 }} />}
      {!table.loading && !table.error && (
        <DataTable
          columns={columns}
          rows={rows}
          rowKey={(row) => row.address}
          maxHeight={520}
          dense
          caption="The study's wallets"
          empty={<EmptyState compact title="No wallets in this list" />}
        />
      )}
    </Panel>
  );
}







// -----------------------------------------------------------
// WalletsSection (default export)
// -----------------------------------------------------------
//
// `filters` carries horizon and period: the period scopes
// the concentration and role charts, the horizon picks the
// role takeaway; the rank buckets and wallet lists cover
// the whole sample.
//
// Used by:
//   - CryptoUpDown
// -----------------------------------------------------------

export default function WalletsSection({ filters }) {

  const buckets = useResultTable('crypto_updown', 'q4_rank_buckets');
  const concentration = useResultTable('crypto_updown', 'q4_concentration');
  const roles = useResultTable('crypto_updown', 'q4_role_pnl');
  const wallets = useResultTable('crypto_updown', 'q4_top_wallets');
  const period = filters.period;
  const shownPeriod = periodLabel(period);


  const bucketRows = buckets.rows
    .filter((row) => RANK_LABELS[row.vol_rank])
    .map((row) => ({ ...row, label: RANK_LABELS[row.vol_rank] }));
  const top = bucketRows.filter((row) => row.vol_rank === '1-10' || row.vol_rank === '11-100');
  const tail = bucketRows.find((row) => row.vol_rank === '10001-max');
  const topNet = top.reduce((sum, row) => sum + row.pnl_net, 0);
  const topGross = top.reduce((sum, row) => sum + row.pnl, 0);
  const bucketsTakeaway = top.length === 2 && tail
    ? `The top 100 wallets (maker share ${top.map((row) => formatPercent(row.mean_maker_share, { digits: 0 })).join(' and ')}) made ${formatSignedUsd(topGross)} gross and ${formatSignedUsd(topNet)} after fees; the ${formatNumber(tail.n_wallets, { compact: true })} smallest lost ${formatSignedUsd(tail.pnl_net)}.`
    : null;

  const concentrationRows = useMemo(() => HORIZON_ORDER
    .map((horizon) => concentration.rows.find((row) => row.period === period && row.horizon === horizon))
    .filter(Boolean)
    .map((row) => ({ ...row, label: row.horizon === 'ALL' ? 'All' : horizonLabel(row.horizon) })), [concentration.rows, period]);
  const pooled = concentrationRows.find((row) => row.horizon === 'ALL');

  const roleRows = useMemo(() => HORIZON_ORDER
    .map((horizon) => {
      const of = (maker) => roles.rows.find((row) => row.period === period && row.horizon === horizon && String(row.maker) === maker);
      const maker = of('True');
      const taker = of('False');
      if (!maker && !taker) return null;
      return {
        horizon,
        label: horizonLabel(horizon),
        maker: maker?.pnl_per_usd,
        taker: taker?.pnl_per_usd,
        makerPnl: maker?.pnl,
        takerPnl: taker?.pnl,
        usd: (maker?.usd ?? 0) + (taker?.usd ?? 0),
      };
    })
    .filter(Boolean), [roles.rows, period]);
  const focusRole = roleRows.find((row) => row.horizon === filters.horizon);

  const statusOf = (table, rows) => (table.loading ? 'loading' : table.error ? 'error' : rows.length ? 'ready' : 'empty');


  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 items-start">
        <ChartCard
          title="Who earns and who pays"
          subtitle="PnL after the modeled taker fees by the wallet's place in the volume ranking · whole period"
          status={statusOf(buckets, bucketRows)}
          height={260}
          error={buckets.error}
          onRetry={buckets.refetch}
          takeaway={bucketsTakeaway}
          table={bucketRows.length ? {
            rowKey: (row) => row.vol_rank,
            rows: bucketRows,
            columns: [
              { key: 'label', label: 'Rank' },
              { key: 'n_wallets', label: 'Wallets', align: 'right', render: (row) => formatNumber(row.n_wallets) },
              { key: 'vol_share', label: 'Volume share', align: 'right', render: (row) => formatPercent(row.vol_share) },
              { key: 'mean_maker_share', label: 'Maker share', align: 'right', render: (row) => formatPercent(row.mean_maker_share, { digits: 0 }) },
              { key: 'pnl', label: 'Gross PnL', align: 'right', render: (row) => <SignedValue value={row.pnl} /> },
              { key: 'pnl_net', label: 'After fees', align: 'right', render: (row) => <SignedValue value={row.pnl_net} /> },
              { key: 'share_profitable_net', label: 'Profitable', align: 'right', render: (row) => formatPercent(row.share_profitable_net, { digits: 0 }) },
            ],
          } : null}
          note="Rank — by the wallet's total volume in the Up/Down markets. Fees modeled on the recovered regimes."
        >
          <BarChart
            data={bucketRows}
            categoryKey="label"
            series={[{ key: 'pnl_net', name: 'PnL after fees' }]}
            orientation="horizontal"
            diverging
            valueFormat={(value) => (value ? formatSignedUsd(value) : '$0')}
            reference={{ value: 0 }}
            categoryWidth={96}
          />
        </ChartCard>

        <ChartCard
          title="How concentrated the volume is"
          subtitle={`Volume share of the largest wallets · ${shownPeriod}`}
          status={statusOf(concentration, concentrationRows)}
          height={320}
          error={concentration.error}
          onRetry={concentration.refetch}
          takeaway={pooled ? `${shownPeriod}: ${formatNumber(pooled.n_wallets, { compact: true })} wallets traded; the top 10 / 100 / 1,000 hold ${formatPercent(pooled.top10)} / ${formatPercent(pooled.top100)} / ${formatPercent(pooled.top1000)} of the volume.` : null}
          table={concentrationRows.length ? {
            rowKey: (row) => row.horizon,
            rows: concentrationRows,
            columns: [
              { key: 'label', label: 'Horizon' },
              { key: 'n_wallets', label: 'Wallets', align: 'right', render: (row) => formatNumber(row.n_wallets) },
              { key: 'matched_usd', label: 'Volume', align: 'right', render: (row) => formatUsd(row.matched_usd) },
              { key: 'top10', label: 'Top 10', align: 'right', render: (row) => formatPercent(row.top10) },
              { key: 'top100', label: 'Top 100', align: 'right', render: (row) => formatPercent(row.top100) },
              { key: 'top1000', label: 'Top 1,000', align: 'right', render: (row) => formatPercent(row.top1000) },
            ],
          } : null}
          note="Longer horizons have smaller books — their volume is more concentrated."
        >
          <BarChart
            data={concentrationRows}
            categoryKey="label"
            series={[
              { key: 'top10', name: 'Top 10', colorIndex: 0 },
              { key: 'top100', name: 'Top 100', colorIndex: 1 },
              { key: 'top1000', name: 'Top 1,000', colorIndex: 2 },
            ]}
            orientation="horizontal"
            valueFormat={(value) => formatPercent(value, { digits: 0 })}
            valueDomain={[0, 1]}
            categoryWidth={64}
          />
        </ChartCard>
      </div>

      <ChartCard
        title="Makers and takers"
        subtitle={`Return per $1 by side · ${shownPeriod} · before fees`}
        status={statusOf(roles, roleRows)}
        height={260}
        error={roles.error}
        onRetry={roles.refetch}
        takeaway={focusRole ? readRoles(focusRole) : null}
        table={roleRows.length ? {
          rowKey: (row) => row.horizon,
          rows: roleRows,
          columns: [
            { key: 'label', label: 'Horizon' },
            { key: 'usd', label: 'Volume', align: 'right', render: (row) => formatUsd(row.usd) },
            { key: 'maker', label: 'Makers', align: 'right', render: (row) => pct(row.maker) },
            { key: 'makerPnl', label: "Makers' PnL", align: 'right', render: (row) => <SignedValue value={row.makerPnl} /> },
            { key: 'taker', label: 'Takers', align: 'right', render: (row) => pct(row.taker) },
            { key: 'takerPnl', label: "Takers' PnL", align: 'right', render: (row) => <SignedValue value={row.takerPnl} /> },
          ],
        } : null}
        note="Return — the PnL in resolved markets divided by that side's volume."
      >
        <BarChart
          data={roleRows}
          categoryKey="label"
          series={[
            { key: 'maker', name: 'Makers', colorIndex: 0 },
            { key: 'taker', name: 'Takers', colorIndex: 1 },
          ]}
          valueFormat={pct}
          reference={{ value: 0 }}
        />
      </ChartCard>

      <WalletsTable table={wallets} />
    </div>
  );
}
