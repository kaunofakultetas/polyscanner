// -----------------------------------------------------------
//  [*] SmartMoney — LuckSection
//
//  Skill or luck (research/skill Q2, Q3)?
//
//    q2_luck_<universe>      — per sample-size stratum, the
//                              share of wallets with t > 2 in the
//                              real data vs under a bootstrap
//                              null where every wallet's true
//                              skill is zero; the takeaway quotes
//                              the Barras–Scaillet–Wermers share
//                              of genuinely skilled wallets
//                              (pi_plus_0.05, its FDR) and the
//                              reliably unskilled tail
//                              (pi_minus_0.2) — the γ the
//                              study's own table uses for each
//    q3_minsample_<universe> — how well the recommended score
//                              (tstat_roi_g) ranks next-quarter
//                              edge (rank IC, averaged over the
//                              windows) by how many events a
//                              wallet had before: nothing below
//                              ~10, clearly positive from 100+
//
//  Split into (root component last):
//
//    STRATA      — the luck strata in order
//    UNITS       — the prior-sample buckets in order
//    SCORE       — the recommended score's key
//    LuckSection — the section (default export)
//
//  Used by:
//    - SmartMoney
// -----------------------------------------------------------

import { useMemo } from 'react';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import BarChart from '@/components/Charts/BarChart/BarChart';
import useResultTable from '@/hooks/useResultTable';
import { formatNumber, formatPercent } from '@/utils/format';


// Sample-size strata of the luck test (events traded)
const STRATA = ['10-19', '20-49', '50-99', '100-299', '300-999', '1000+'];

// Prior-sample buckets of the IC test (events before)
const UNITS = ['1-2', '3-4', '5-9', '10-19', '20-49', '50-99', '100-299', '300+'];

// The study's recommended score
const SCORE = 'tstat_roi_g';







// -----------------------------------------------------------
// LuckSection (default export)
// -----------------------------------------------------------
//
// `filters` carries the universe, which picks the section's
// two tables and names the markets in the subtitle.
//
// Used by:
//   - SmartMoney
// -----------------------------------------------------------

export default function LuckSection({ filters }) {

  const luck = useResultTable('skill', `q2_luck_${filters.universe}`);
  const sample = useResultTable('skill', `q3_minsample_${filters.universe}`);


  const strata = STRATA
    .map((stratum) => luck.rows.find((row) => row.null === 'B_bootstrap' && row.stratum === stratum))
    .filter(Boolean)
    .map((row) => ({ ...row, label: row.stratum.replace('-', '–') }));
  const all = luck.rows.find((row) => row.null === 'B_bootstrap' && row.stratum === 'all');

  const ic = useMemo(() => UNITS.map((units) => {
    const values = sample.rows.filter((row) => row.score === SCORE && row.prior_units === units && row.ic_edge !== null).map((row) => row.ic_edge);
    return values.length ? { units, label: units.replace('-', '–'), ic: values.reduce((sum, v) => sum + v, 0) / values.length, windows: values.length } : null;
  }).filter(Boolean), [sample.rows]);
  const big = ic.find((row) => row.units === '300+');
  const small = ic.filter((row) => ['1-2', '3-4', '5-9'].includes(row.units));

  const pct = (value) => formatPercent(value, { digits: 1 });


  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 items-start">
      <ChartCard
        title="Skill or luck?"
        subtitle={`Share of wallets with t > 2: real data vs luck alone · by number of trades · ${filters.universe === 'updown' ? 'crypto Up/Down' : 'non-Up/Down'} markets`}
        status={luck.loading ? 'loading' : luck.error ? 'error' : strata.length ? 'ready' : 'empty'}
        height={Math.max(300, strata.length * 46 + 70)}
        error={luck.error}
        onRetry={luck.refetch}
        takeaway={all ? `Real skill is held by about ${pct(all['pi_plus_0.05'])} of wallets (false discovery rate ${pct(all['fdr_plus_0.05'])}); ${pct(all['pi_minus_0.2'])} are reliably unskilled. ${pct(all.real_share_t_gt2)} have t > 2, where luck alone would give ${pct(all.null_share_t_gt2)}.` : null}
        table={strata.length ? {
          rowKey: (row) => row.stratum,
          rows: strata,
          columns: [
            { key: 'label', label: 'Events' },
            { key: 'wallets', label: 'Wallets', align: 'right', render: (row) => formatNumber(row.wallets) },
            { key: 'real', label: 't > 2 (real)', align: 'right', render: (row) => pct(row.real_share_t_gt2) },
            { key: 'null', label: 't > 2 (luck)', align: 'right', render: (row) => pct(row.null_share_t_gt2) },
            { key: 'real_neg', label: 't < −2', align: 'right', render: (row) => pct(row.real_share_t_lt_m2) },
            { key: 'skilled', label: 'Skilled', align: 'right', render: (row) => pct(row['pi_plus_0.05']) },
            { key: 'unskilled', label: 'Unskilled', align: 'right', render: (row) => pct(row['pi_minus_0.2']) },
          ],
        } : null}
        note="The null hypothesis: every wallet's true skill is zero (bootstrap); the skilled and unskilled shares by the Barras–Scaillet–Wermers method (γ = 0.05 and γ = 0.2, as in the study's table)."
      >
        <BarChart
          data={strata}
          categoryKey="label"
          series={[
            { key: 'real_share_t_gt2', name: 'Real data', colorIndex: 0 },
            { key: 'null_share_t_gt2', name: 'Luck alone', colorIndex: 1 },
          ]}
          orientation="horizontal"
          valueFormat={(value) => formatPercent(value, { digits: Math.abs(value * 100 - Math.round(value * 100)) > 1e-9 ? 1 : 0 })}
          categoryWidth={72}
        />
      </ChartCard>

      <ChartCard
        title="Sample size is everything"
        subtitle="How well the recommended score ranks the next quarter's edge (rank IC), by the number of earlier events"
        status={sample.loading ? 'loading' : sample.error ? 'error' : ic.length ? 'ready' : 'empty'}
        height={Math.max(300, ic.length * 34 + 50)}
        error={sample.error}
        onRetry={sample.refetch}
        takeaway={big ? `Below 10 events the score predicts nothing (IC ${small.map((row) => row.ic.toFixed(2)).join(', ')}), but with 300+ events its IC is ${big.ic.toFixed(2)}: only wallets with a long history can be judged.` : null}
        table={ic.length ? {
          rowKey: (row) => row.units,
          rows: ic,
          columns: [
            { key: 'label', label: 'Earlier events' },
            { key: 'windows', label: 'Windows', align: 'right' },
            { key: 'ic', label: 'Mean IC', align: 'right', render: (row) => row.ic.toFixed(3) },
          ],
        } : null}
        note="IC is the rank correlation between the score and the next quarter's edge, averaged over the quarterly windows."
      >
        <BarChart
          data={ic}
          categoryKey="label"
          series={[{ key: 'ic', name: 'Mean IC' }]}
          orientation="horizontal"
          valueFormat={(value) => Number(value).toFixed(2)}
          reference={{ value: 0 }}
          categoryWidth={72}
        />
      </ChartCard>
    </div>
  );
}
