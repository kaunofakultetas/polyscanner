// -----------------------------------------------------------
//  [*] SmartMoney — PersistenceSection
//
//  Does skill persist (research/skill Q3)? With the study's
//  recommended score (tstat_roi_g — the cluster-robust ROI
//  t-statistic, variance floored by what fair prices alone
//  would produce, positive edge only):
//
//    q3_topn_<universe>   — the top 100 / 1,000 wallets'
//                           pooled next-quarter ROI with CIs,
//                           in the 2023–25 selection quarters
//                           and the 2026 hold-out
//    top_wallets_<universe> — the current top wallets by the
//                           score (first 100), each row opening
//                           its wallet page
//
//  Much of the persistent skill is market making — spread
//  captured by closing trades, not held positions — which the
//  note says.
//
//  Split into (root component last):
//
//    SCORE              — the recommended score's key
//    STYLE_LABELS       — mm / mixed / directional
//    PersistenceSection — the section (default export)
//
//  Used by:
//    - SmartMoney
// -----------------------------------------------------------

import { useNavigate } from 'react-router-dom';

import Panel from '@/components/Admin/Widget/Panel';
import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import DotWhiskerChart from '@/components/Charts/DotWhiskerChart/DotWhiskerChart';
import DataTable from '@/components/DataTable/DataTable';
import HexId from '@/components/Other/HexId/HexId';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import QueryError from '@/components/Other/QueryError/QueryError';
import SignedValue from '@/components/Other/SignedValue/SignedValue';
import useResultTable from '@/hooks/useResultTable';
import { categoryLabel } from '@/utils/constants';
import { formatNumber, formatPercent, formatPp, formatScore, formatUsd } from '@/utils/format';


// The study's recommended score
const SCORE = 'tstat_roi_g';

// Trading styles of the top-wallets table
const STYLE_LABELS = { mm: 'Market maker', mixed: 'Mixed', directional: 'Directional' };







// -----------------------------------------------------------
// PersistenceSection (default export)
// -----------------------------------------------------------
//
// `filters` carries the universe, which picks the section's
// two tables and names the markets in the subtitle. A row of
// the top wallets opens that wallet's page, as the panel's
// subtitle says.
//
// Used by:
//   - SmartMoney
// -----------------------------------------------------------

export default function PersistenceSection({ filters }) {

  const navigate = useNavigate();
  const topn = useResultTable('skill', `q3_topn_${filters.universe}`);
  const wallets = useResultTable('skill', `top_wallets_${filters.universe}`);


  const rows = [100, 1000].flatMap((n) => ['select', 'holdout']
    .map((period) => topn.rows.find((row) => row.score === SCORE && row.top_n === n && row.period === period))
    .filter(Boolean))
    .map((row) => ({ ...row, label: `Top ${formatNumber(row.top_n)} · ${row.period === 'holdout' ? '2026 hold-out' : '2023–25 selection'}` }));
  const hold = rows.find((row) => row.top_n === 1000 && row.period === 'holdout');
  const pct = (value) => formatPercent(value, { digits: 2, signed: true });
  const top = wallets.rows.slice(0, 100);


  return (
    <div className="flex flex-col gap-4">
      <ChartCard
        title="Does skill persist into the next quarter?"
        subtitle={`Pooled next-quarter return of the top wallets by score · ${filters.universe === 'updown' ? 'crypto Up/Down' : 'non-Up/Down'} markets · 95% CI`}
        status={topn.loading ? 'loading' : topn.error ? 'error' : rows.length ? 'ready' : 'empty'}
        height={220}
        error={topn.error}
        onRetry={topn.refetch}
        takeaway={hold ? `The top 1,000 by score earned ${pct(hold.roi)} [${pct(hold.roi_lo)}, ${pct(hold.roi_hi)}] the next quarter in the 2026 hold-out, but they were the maker on ${formatPercent(hold.maker_share, { digits: 0 })} of their volume: the most persistent skill is market making, i.e. capturing the spread, not predicting outcomes.` : null}
        table={rows.length ? {
          rowKey: (row) => row.label,
          rows,
          columns: [
            { key: 'label', label: 'Group' },
            { key: 'usd', label: 'Volume', align: 'right', render: (row) => formatUsd(row.usd) },
            { key: 'roi', label: 'ROI', align: 'right', render: (row) => `${pct(row.roi)} [${pct(row.roi_lo)}, ${pct(row.roi_hi)}]` },
            { key: 'edge', label: 'Edge', align: 'right', render: (row) => formatPp(row.edge, { digits: 2, signed: true }) },
            { key: 'maker_share', label: 'Maker share', align: 'right', render: (row) => formatPercent(row.maker_share, { digits: 0 }) },
          ],
        } : null}
        note="The score is the ROI t-statistic with its variance floored, for wallets with a positive price edge only; before fees."
      >
        <DotWhiskerChart
          name="ROI"
          data={rows.map((row) => ({ label: row.label, value: row.roi, lo: row.roi_lo, hi: row.roi_hi }))}
          valueFormat={(value) => formatPercent(value, { digits: 1, signed: true })}
          reference={{ value: 0 }}
          labelWidth={190}
        />
      </ChartCard>

      <Panel title="Top wallets by score" subtitle="First 100 · skill score (t) · a row opens its wallet" flush>
        {wallets.loading && <PageLoading minHeight={200} />}
        {!wallets.loading && wallets.error && <QueryError error={wallets.error} onRetry={wallets.refetch} sx={{ m: 2 }} />}
        {!wallets.loading && !wallets.error && (
          <DataTable
            dense
            maxHeight={520}
            caption="Top wallets by skill score"
            rows={top}
            // A row without an address (an empty CSV cell) falls
            // back to its index — an undefined key is React's
            // missing-key error — and opens nothing
            rowKey={(row, index) => row.address ?? index}
            onRowClick={(row) => row.address && navigate(`/wallets/${row.address}`)}
            columns={[
              { key: 'rank', label: '#', align: 'right' },
              { key: 'address', label: 'Wallet', render: (row) => <HexId value={row.address} to={`/wallets/${row.address}`} /> },
              { key: 'score', label: 'Score (t)', align: 'right', render: (row) => formatScore(row.score) },
              { key: 'n_markets', label: 'Markets', align: 'right', render: (row) => formatNumber(row.n_markets) },
              { key: 'volume_usd', label: 'Volume', align: 'right', render: (row) => formatUsd(row.volume_usd) },
              { key: 'pnl_usd', label: 'PnL', align: 'right', render: (row) => <SignedValue value={row.pnl_usd} /> },
              { key: 'roi', label: 'ROI', align: 'right', render: (row) => <SignedValue value={row.roi} format="percent" /> },
              { key: 'category_focus', label: 'Category', render: (row) => `${categoryLabel(row.category_focus) ?? '—'} · ${formatPercent(row.category_focus_share, { digits: 0 })}` },
              { key: 'maker_share', label: 'Maker share', align: 'right', render: (row) => formatPercent(row.maker_share, { digits: 0 }) },
              { key: 'style', label: 'Style', render: (row) => STYLE_LABELS[row.style] ?? row.style },
            ]}
          />
        )}
      </Panel>
    </div>
  );
}
