// -----------------------------------------------------------
//  [*] TraderTaxonomy — InsiderSection
//
//  Is there an insider edge? research/traders tested the
//  classic pattern — a fresh wallet placing a big longshot
//  bet — with ins_longshot_fresh_stake: for fresh and old
//  wallets per stake bucket, how often such bets win against
//  the price they paid (win rate / mean price, 1 = the price
//  was fair, with the win rate's CI scaled by the price), and
//  what copying them 5 minutes later returned. Fresh wallets'
//  big longshots win LESS often than priced — no insider edge,
//  and copying loses.
//
//  Split into (root component last):
//
//    STAKES         — the stake buckets in order
//    ratioText      — a wins-to-price ratio, two decimals
//    InsiderSection — the section (default export)
//
//  Used by:
//    - TraderTaxonomy
// -----------------------------------------------------------


import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import DotWhiskerChart from '@/components/Charts/DotWhiskerChart/DotWhiskerChart';
import { EMPTY, formatNumber, formatPercent, formatPrice, formatUsd, isMissing } from '@/utils/format';


// The stake buckets of the table, smallest first
const STAKES = ['50-500', '500-2k', '2k-10k', '10k+'];







// -----------------------------------------------------------
// ratioText
// -----------------------------------------------------------
//
// A ratio of wins to price with two decimals, or "—" for a
// cell the study leaves empty (bare toFixed would throw on
// it).
//
// Used by:
//   - InsiderSection (below) — the table's ratio column and
//     the chart's values
// -----------------------------------------------------------

function ratioText(value) {
  return isMissing(value) ? EMPTY : Number(value).toFixed(2);
}







// -----------------------------------------------------------
// InsiderSection (default export)
// -----------------------------------------------------------
//
// `filters` carries grp; `table` is the root's
// ins_longshot_fresh_stake table (its insider tile reads it
// too).
//
// Used by:
//   - TraderTaxonomy
// -----------------------------------------------------------

export default function InsiderSection({ filters, table }) {

  const rows = ['True', 'False'].flatMap((fresh) => STAKES
    .map((stake) => table.rows.find((row) => row.grp === filters.grp && String(row.fresh) === fresh && row.stake_b === stake))
    .filter(Boolean))
    .map((row) => ({
      ...row,
      label: `${String(row.fresh) === 'True' ? 'Fresh' : 'Old'} wallets · $${row.stake_b.replace('-', '–')}`,
      // A bound the study left empty stays missing — divided by
      // the price it would become 0 and draw a 0–0 CI
      lo: row.mean_q && !isMissing(row.win_lo) ? row.win_lo / row.mean_q : null,
      hi: row.mean_q && !isMissing(row.win_hi) ? row.win_hi / row.mean_q : null,
    }));

  const fresh = rows.filter((row) => String(row.fresh) === 'True' && row.episodes >= 100);
  // An empty ratio is left out of the range rather than read
  // as 0
  const ratios = fresh.map((row) => row.win_over_q).filter((value) => !isMissing(value)).map(Number);
  const edge = fresh.filter((row) => row.lo !== null && row.lo > 1);
  const biggest = rows.find((row) => String(row.fresh) === 'True' && row.stake_b === '10k+');
  const range = ratios.length ? `wins-to-price ratio ${Math.min(...ratios).toFixed(2)}–${Math.max(...ratios).toFixed(2)}${biggest ? ` (≥ $10k: ${formatPercent(biggest.win_rate)} won at a price of ${formatPrice(biggest.mean_q)})` : ''}` : '';
  const takeaway = !ratios.length ? null : edge.length
    ? `Fresh wallets' ${edge.map((row) => `$${row.stake_b.replace('-', '–')}`).join(', ')} bets win reliably more often than the price implies: ${range}.`
    : `Fresh wallets' big longshot bets win no more often than the price implies: ${range} — no insider edge found.`;


  return (
    <ChartCard
      title="Do fresh wallets' bets know more?"
      subtitle={`Longshot bets (price < 20¢): win rate / price paid · ${filters.grp === 'updown' ? 'crypto Up/Down' : 'non-Up/Down'} markets · 95% CI`}
      status={table.loading ? 'loading' : table.error ? 'error' : rows.length ? 'ready' : 'empty'}
      height={Math.max(240, rows.length * 30 + 50)}
      error={table.error}
      onRetry={table.refetch}
      takeaway={takeaway}
      table={rows.length ? {
        rowKey: (row) => row.label,
        rows,
        columns: [
          { key: 'label', label: 'Group' },
          { key: 'episodes', label: 'Bets', align: 'right', render: (row) => formatNumber(row.episodes) },
          { key: 'stake', label: 'Amount', align: 'right', render: (row) => formatUsd(row.stake) },
          { key: 'mean_q', label: 'Mean price', align: 'right', render: (row) => formatPrice(row.mean_q) },
          { key: 'win_rate', label: 'Won', align: 'right', render: (row) => formatPercent(row.win_rate) },
          { key: 'win_over_q', label: 'Ratio', align: 'right', render: (row) => ratioText(row.win_over_q) },
          { key: 'copy', label: 'Copy after 5 min', align: 'right', render: (row) => formatPercent(row.copy_ret_c0, { digits: 0, signed: true }) },
        ],
      } : null}
      note="1 means the price was fair; below 1 the bet wins less often than the price paid implies. Fresh wallets made their first trade recently; the copy return is the same bet placed 5 min later."
    >
      <DotWhiskerChart
        name="Wins / price ratio"
        data={rows.map((row) => ({ label: row.label, value: row.win_over_q, lo: row.lo, hi: row.hi, n: row.episodes }))}
        valueFormat={ratioText}
        reference={{ value: 1, label: 'Fair price' }}
        labelWidth={160}
      />
    </ChartCard>
  );
}
