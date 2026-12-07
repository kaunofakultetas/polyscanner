// -----------------------------------------------------------
//  [*] TraderTaxonomy — ArchetypeSection
//
//  Who wins and who loses, by trader archetype (research/
//  traders):
//
//    seg_archetype_pnl_ci — resolved PnL per archetype in the
//                           page's market group (outside crypto
//                           up/down, or inside it), with event-
//                           clustered CIs, as diverging bars
//    seg_archetypes       — the archetype profiles: wallets,
//                           volume share, maker share, share
//                           profitable, median wallet PnL
//    prod_agreement       — how well the production rules (from
//                           WalletMarket aggregates alone)
//                           reproduce the research labels
//
//  The profiles table carries each archetype's rule (the
//  chip's tooltip and a column).
//
//  Split into (root component last):
//
//    GROUP_LABELS     — other / updown in words
//    signedBp         — basis points with an explicit sign
//    readPnl          — the PnL takeaway
//    ArchetypeSection — the section (default export)
//
//  Used by:
//    - TraderTaxonomy
// -----------------------------------------------------------


import Panel from '@/components/Admin/Widget/Panel';
import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import BarChart from '@/components/Charts/BarChart/BarChart';
import DataTable from '@/components/DataTable/DataTable';
import ArchetypeChip from '@/components/Other/ArchetypeChip/ArchetypeChip';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import QueryError from '@/components/Other/QueryError/QueryError';
import SignedValue from '@/components/Other/SignedValue/SignedValue';
import useResultTable from '@/hooks/useResultTable';
import { ARCHETYPES, archetypeHint, archetypeLabel } from '@/utils/constants';
import { EMPTY, formatNumber, formatPercent, formatSignedUsd, formatUsd, isMissing } from '@/utils/format';


// The two market groups of the study's split
const GROUP_LABELS = { other: 'non-Up/Down markets', updown: 'crypto Up/Down markets' };







// -----------------------------------------------------------
// signedBp
// -----------------------------------------------------------
//
// Basis points rounded to whole ones with an explicit sign
// (the true minus) — none for a value that rounds to zero,
// which would otherwise read "−0" — or "—" for a cell the
// study leaves empty.
//
// Used by:
//   - ArchetypeSection (below) — the PnL table's bp column
// -----------------------------------------------------------

function signedBp(value) {

  if (isMissing(value)) return EMPTY;
  const amount = Number(value);
  const body = Math.abs(amount).toFixed(0);
  if (Number(body) === 0) return body;
  return `${amount > 0 ? '+' : '−'}${body}`;
}







// -----------------------------------------------------------
// readPnl
// -----------------------------------------------------------
//
// The best and the worst archetype in one sentence, with
// how many archetypes are reliably positive / negative.
//
// Used by:
//   - ArchetypeSection (below)
// -----------------------------------------------------------

function readPnl(rows) {

  if (!rows.length) return null;
  const best = rows[0];
  const worst = rows[rows.length - 1];
  const ci = (row) => `${formatSignedUsd(row.pnl)} [${formatSignedUsd(row.pnl_lo)}, ${formatSignedUsd(row.pnl_hi)}]`;
  const winners = rows.filter((row) => row.pnl_lo > 0).length;
  const losers = rows.filter((row) => row.pnl_hi < 0).length;
  return `The biggest earner is "${archetypeLabel(best.archetype)}" at ${ci(best)}, the biggest loser "${archetypeLabel(worst.archetype)}" at ${ci(worst)}; ${winners} of ${rows.length} archetypes are reliably profitable, ${losers} reliably losing.`;
}







// -----------------------------------------------------------
// ArchetypeSection (default export)
// -----------------------------------------------------------
//
// `filters` carries grp; `profiles` is the root's
// seg_archetypes table (its tiles read it too).
//
// Used by:
//   - TraderTaxonomy
// -----------------------------------------------------------

export default function ArchetypeSection({ filters, profiles }) {

  const pnl = useResultTable('traders', 'seg_archetype_pnl_ci');
  const agreement = useResultTable('traders', 'prod_agreement');
  const grp = filters.grp;


  const pnlRows = pnl.rows
    .filter((row) => row.grp === grp)
    .map((row) => ({ ...row, label: archetypeLabel(row.archetype) }))
    .sort((a, b) => b.pnl - a.pnl);

  const order = ARCHETYPES.map((entry) => entry.value);
  const profileRows = profiles.rows
    .map((row) => ({ ...row, prod: agreement.rows.find((a) => a.archetype === row.archetype) }))
    .sort((a, b) => order.indexOf(a.archetype) - order.indexOf(b.archetype));


  return (
    <div className="flex flex-col gap-4">
      <ChartCard
        title="Who wins and who loses"
        subtitle={`PnL in resolved markets by archetype · ${GROUP_LABELS[grp]} · 95% CI`}
        status={pnl.loading ? 'loading' : pnl.error ? 'error' : pnlRows.length ? 'ready' : 'empty'}
        height={Math.max(260, pnlRows.length * 30 + 50)}
        error={pnl.error}
        onRetry={pnl.refetch}
        takeaway={readPnl(pnlRows)}
        table={pnlRows.length ? {
          rowKey: (row) => row.archetype,
          rows: pnlRows,
          columns: [
            { key: 'archetype', label: 'Archetype', render: (row) => <ArchetypeChip archetype={row.archetype} /> },
            { key: 'events', label: 'Events', align: 'right', render: (row) => formatNumber(row.events) },
            { key: 'usd', label: 'Volume', align: 'right', render: (row) => formatUsd(row.usd) },
            { key: 'pnl', label: 'PnL', align: 'right', render: (row) => `${formatSignedUsd(row.pnl)} [${formatSignedUsd(row.pnl_lo)}, ${formatSignedUsd(row.pnl_hi)}]` },
            { key: 'bp', label: 'bp of volume', align: 'right', render: (row) => signedBp(row.bp) },
          ],
        } : null}
        note='CIs are clustered by event. The archetype comes from the production rules; "Insider-like" is decided ex post, from a bet that already won.'
      >
        <BarChart
          data={pnlRows}
          categoryKey="label"
          series={[{ key: 'pnl', name: 'PnL', errors: { lo: 'pnl_lo', hi: 'pnl_hi' } }]}
          orientation="horizontal"
          diverging
          valueFormat={(value) => (value ? formatSignedUsd(value) : '$0')}
          reference={{ value: 0 }}
          categoryWidth={130}
        />
      </ChartCard>

      <Panel title="Archetype profiles" subtitle="Whole period, all markets · the rule is the production definition" flush>
        {profiles.loading && <PageLoading minHeight={200} />}
        {!profiles.loading && profiles.error && <QueryError error={profiles.error} onRetry={profiles.refetch} sx={{ m: 2 }} />}
        {!profiles.loading && !profiles.error && (
          <DataTable
            dense
            caption="Archetype profiles"
            rows={profileRows}
            // A row without its archetype (an empty CSV cell) falls
            // back to its index — an undefined key is React's
            // missing-key error
            rowKey={(row, index) => row.archetype ?? index}
            columns={[
              {
                key: 'archetype',
                label: 'Archetype and rule',
                wrap: true,
                render: (row) => (
                  <span className="flex flex-col items-start gap-1 min-w-[240px] max-w-[340px]">
                    <ArchetypeChip archetype={row.archetype} />
                    <span className="text-[12px] leading-snug text-gray-600">{archetypeHint(row.archetype) ?? '—'}</span>
                  </span>
                ),
              },
              { key: 'wallets', label: 'Wallets', align: 'right', render: (row) => `${formatNumber(row.wallets, { compact: true })} · ${formatPercent(row.wallet_share, { digits: 2 })}` },
              { key: 'vol_share', label: 'Volume share', align: 'right', render: (row) => formatPercent(row.vol_share) },
              { key: 'maker_share', label: 'Maker share', align: 'right', render: (row) => formatPercent(row.maker_share, { digits: 0 }) },
              { key: 'share_profitable', label: 'Profitable', align: 'right', render: (row) => formatPercent(row.share_profitable, { digits: 0 }) },
              { key: 'pnl_total', label: 'Total PnL', align: 'right', render: (row) => <SignedValue value={row.pnl_total} /> },
              { key: 'median', label: 'Median wallet', align: 'right', render: (row) => <SignedValue value={row.pnl_per_wallet_median} /> },
              { key: 'prod', label: 'Production agreement', align: 'right', headerTitle: 'How well the production rules match the study\'s labels: recall / precision', render: (row) => (row.prod ? `${formatPercent(row.prod.recall, { digits: 0 })} / ${formatPercent(row.prod.precision, { digits: 0 })}` : '—') },
            ]}
          />
        )}
      </Panel>
    </div>
  );
}
