// -----------------------------------------------------------
//  [*] Signals — SkillSection
//
//  Does skill persist? The point-in-time skill score —
//  Σ min(pnl, vol) / (Σ vol + V0) over markets resolved before
//  the week — ranked at three training split dates, against
//  the wallets' ROI on the next 6 months of new positions:
//
//    skill_persistence — the future ROI of the top 5 %, all
//                        eligible and the bottom 5 % wallets per
//                        split date for the chosen variant (V0 =
//                        $100k, cap 1× volume, ≥ 10 markets); the
//                        takeaway quotes the Spearman range over
//                        all 27 variants × 3 dates (always > 0,
//                        but small: skill persists weakly)
//    skill_thresholds  — the frozen tier cuts (training wallet-
//                        week quantiles) for the main and the
//                        crypto up/down domain, in the footer
//
//  Split into (root component last):
//
//    TIERS        — the tier rows of the thresholds table
//    pct          — a ROI as a signed percent, two decimals
//    SkillSection — the section (default export)
//
//  Used by:
//    - Signals
// -----------------------------------------------------------


import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import BarChart from '@/components/Charts/BarChart/BarChart';
import DataTable from '@/components/DataTable/DataTable';
import useResultTable from '@/hooks/useResultTable';
import { formatNumber, formatPercent, formatUsd, isMissing } from '@/utils/format';
import { CHOSEN_SKILL, fixedText } from '../signalsLabels';


// The tier cuts shown, strongest first (skill_thresholds
// columns)
const TIERS = [
  { label: 'Top 1%', column: 'skill_q99', rule: '≥' },
  { label: 'Top 5% (skilled)', column: 'skill_q95', rule: '≥' },
  { label: 'Top 10%', column: 'skill_q90', rule: '≥' },
  { label: 'Bottom 5%', column: 'skill_q05', rule: '≤' },
];







// -----------------------------------------------------------
// pct
// -----------------------------------------------------------
//
// A future ROI as a signed percent with two decimals (the
// tiers differ by fractions of a percent).
//
// Used by:
//   - SkillSection (below)
// -----------------------------------------------------------

function pct(value) {
  return formatPercent(value, { digits: 2, signed: true });
}







// -----------------------------------------------------------
// SkillSection (default export)
// -----------------------------------------------------------
//
// `skill` = the root's skill_persistence table (its tiles
// read it too).
//
// Used by:
//   - Signals
// -----------------------------------------------------------

export default function SkillSection({ skill }) {

  const thresholds = useResultTable('signals', 'skill_thresholds');


  const chosen = skill.rows
    .filter((row) => Number(row.v0) === CHOSEN_SKILL.v0 && Number(row.cap) === CHOSEN_SKILL.cap && Number(row.n_min) === CHOSEN_SKILL.n_min)
    .sort((a, b) => String(a.split).localeCompare(String(b.split)))
    .map((row) => ({ ...row, label: String(row.split).slice(0, 7) }));
  const spearmans = skill.rows.map((row) => row.spearman).filter((value) => value !== null && value !== undefined);
  const last = chosen[chosen.length - 1];

  const takeaway = spearmans.length && last
    ? `Across all ${formatNumber(skill.rows.length / 3)} variants × 3 dates, past skill and future ROI correlate positively but weakly (Spearman ${Math.min(...spearmans).toFixed(2)}–${Math.max(...spearmans).toFixed(2)}); ${last.label}: top 5% ${pct(last.top5_roi)}, all ${pct(last.all_roi)}, bottom 5% ${pct(last.bot5_roi)}.`
    : null;

  const main = thresholds.rows.find((row) => row.dom === 'main');
  const updown = thresholds.rows.find((row) => row.dom === 'ud');

  // A tier cut with up to six decimals, trailing zeros dropped;
  // a cut the table leaves empty reads "—" — Number() would
  // turn it into a 0 that claims a fact
  const cut = (row, column) => (row && !isMissing(row[column]) ? Number(row[column]).toFixed(6).replace(/0+$/, '').replace(/\.$/, '').replace('-', '−') : '—');


  return (
    <ChartCard
      title="Does skill persist?"
      subtitle="Future ROI over 6 months by skill tier before the split date · V0 = $100k, cap 1× volume, ≥ 10 markets"
      status={skill.loading ? 'loading' : skill.error ? 'error' : chosen.length ? 'ready' : 'empty'}
      height={280}
      error={skill.error}
      onRetry={skill.refetch}
      takeaway={takeaway}
      table={chosen.length ? {
        rowKey: (row) => row.split,
        rows: chosen,
        columns: [
          { key: 'label', label: 'Split' },
          { key: 'eligible', label: 'Eligible', align: 'right', render: (row) => formatNumber(row.eligible) },
          { key: 'active_after', label: 'Active after', align: 'right', render: (row) => formatNumber(row.active_after) },
          { key: 'top1_roi', label: 'Top 1%', align: 'right', render: (row) => pct(row.top1_roi) },
          { key: 'top5_roi', label: 'Top 5%', align: 'right', render: (row) => pct(row.top5_roi) },
          { key: 'all_roi', label: 'All', align: 'right', render: (row) => pct(row.all_roi) },
          { key: 'bot5_roi', label: 'Bottom 5%', align: 'right', render: (row) => pct(row.bot5_roi) },
          { key: 'top5_vol_m', label: 'Top 5% volume', align: 'right', render: (row) => formatUsd(row.top5_vol_m * 1e6) },
          { key: 'spearman', label: 'Spearman', align: 'right', render: (row) => fixedText(row.spearman, 3) },
        ],
      } : null}
      footer={main && updown ? (
        <div className="mt-3">
          <div className="mb-1 text-xs font-semibold text-gray-600">Frozen tier thresholds (skill score)</div>
          <DataTable
            dense
            caption="Skill tier thresholds"
            rows={TIERS}
            rowKey={(row) => row.column}
            columns={[
              { key: 'label', label: 'Tier' },
              { key: 'main', label: 'Main markets', align: 'right', render: (row) => `${row.rule} ${cut(main, row.column)}` },
              { key: 'ud', label: 'Crypto Up/Down', align: 'right', render: (row) => `${row.rule} ${cut(updown, row.column)}` },
            ]}
          />
        </div>
      ) : null}
      note="The score is computed only from markets whose outcome was known before the week began; V0 is a pseudo-volume prior that pulls thin records toward 0."
    >
      <BarChart
        data={chosen}
        categoryKey="label"
        series={[
          { key: 'top5_roi', name: 'Top 5%', colorIndex: 0 },
          { key: 'all_roi', name: 'All eligible', colorIndex: 1 },
          { key: 'bot5_roi', name: 'Bottom 5%', colorIndex: 2 },
        ]}
        valueFormat={pct}
        reference={{ value: 0 }}
      />
    </ChartCard>
  );
}
