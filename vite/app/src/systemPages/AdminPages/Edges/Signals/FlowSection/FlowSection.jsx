// -----------------------------------------------------------
//  [*] Signals — FlowSection
//
//  What each kind of flow says, one at a time:
//
//    flow_effects  — the one-feature offset logits: holding the
//                    recalibrated price fixed, how far 1 SD of a
//                    flow feature moves the log-odds of token1
//                    (β with event-clustered CIs), for the page's
//                    family × period. Skilled 24 h imbalance has a
//                    stable positive sign; whale and new-wallet
//                    flow carry nothing consistent
//    flow_by_price — model-free: realized − priced (y − p) per
//                    price bin, split by the flow's side (net
//                    buying / selling / none in 24 h). Markets
//                    with NO skilled flow carry the high-price
//                    overpricing — stale last prints
//
//  Split into (root component last):
//
//    PRICE_FLOWS — the flows flow_by_price has, in order
//    readEffects — the effects takeaway
//    readByPrice — the model-free takeaway
//    FlowSection — the section (default export)
//
//  Used by:
//    - Signals
// -----------------------------------------------------------

import { useMemo, useState } from 'react';

import ChartCard from '@/components/Charts/ChartCard/ChartCard';
import DotWhiskerChart from '@/components/Charts/DotWhiskerChart/DotWhiskerChart';
import LineChart from '@/components/Charts/LineChart/LineChart';
import FilterSelect from '@/components/Other/FilterSelect/FilterSelect';
import useResultTable from '@/hooks/useResultTable';
import { formatNumber, formatPercent, formatPp } from '@/utils/format';
import { binLabel } from '../../edgeLabels';
import { FLOW_FEATURES, FLOW_SIDES, famLabel, fixedText, splitLabel } from '../signalsLabels';


// The flows flow_by_price splits by, skilled first
const PRICE_FLOWS = ['fl_top_24h', 'tf_top_24h', 'fl_bot_24h', 'whale_24h', 'newf_24h', 'ofi_24h'];







// -----------------------------------------------------------
// readEffects
// -----------------------------------------------------------
//
// The strongest feature by |z| and which proxies carry
// nothing (CI straddling 0) — one sentence, its β with an
// explicit sign and its z written as the table writes them
// (fixedText: the true minus, "—" for an empty cell).
//
// Used by:
//   - FlowSection (below)
// -----------------------------------------------------------

function readEffects(rows) {

  if (!rows.length) return null;
  const strongest = [...rows].sort((a, b) => Math.abs(b.z) - Math.abs(a.z))[0];
  const empty = rows.filter((row) => row.lo <= 0 && row.hi >= 0 && ['whale_24h', 'newf_24h'].includes(row.feature)).map((row) => row.label.toLowerCase());
  const beta = fixedText(strongest.beta, 3);
  const signed = strongest.beta > 0 && Number(beta) !== 0 ? `+${beta}` : beta;
  const lead = `The strongest is the ${strongest.label.toLowerCase()}: ${signed} log-odds per SD (z = ${fixedText(strongest.z, 1)})`;
  if (!empty.length) return `${lead}.`;
  return `${lead}; the ${empty.join(' and the ')} ${empty.length === 1 ? 'is' : 'are'} not significant.`;
}







// -----------------------------------------------------------
// readByPrice
// -----------------------------------------------------------
//
// The high-price bin (85–95¢) as a sentence: how overpriced
// the markets without flow are next to those with buying.
//
// Used by:
//   - FlowSection (below)
// -----------------------------------------------------------

function readByPrice(rows) {

  const bin = rows.find((row) => row.pbin === '[0.85, 0.95)');
  if (!bin || bin.none === undefined) return null;
  const signed = (value) => formatPp(value, { signed: true });
  const buy = bin.buy === undefined ? '' : `, against ${signed(bin.buy)} with net buying`;
  return `When the price is 85–95¢ and this flow is absent, realized frequency − price = ${signed(bin.none)}${buy}: the overpricing sits in the markets without flow — stale last trades.`;
}







// -----------------------------------------------------------
// FlowSection (default export)
// -----------------------------------------------------------
//
// `filters` carries fam and split; the model-free card has
// its own flow selector (default: skilled 24 h flow).
//
// Used by:
//   - Signals
// -----------------------------------------------------------

export default function FlowSection({ filters }) {

  const effects = useResultTable('signals', 'flow_effects');
  const byPrice = useResultTable('signals', 'flow_by_price');
  const [flow, setFlow] = useState('fl_top_24h');
  const { fam, split } = filters;


  const effectRows = FLOW_FEATURES
    .map((feature) => {
      const row = effects.rows.find((r) => r.fam === fam && r.split === split && r.feature === feature.value);
      return row ? { ...row, label: feature.label } : null;
    })
    .filter(Boolean);

  const bins = useMemo(() => {
    const rows = byPrice.rows.filter((row) => row.fam === fam && row.split === split && row.flow === flow);
    const pbins = [...new Set(rows.map((row) => row.pbin))].sort((a, b) => parseFloat(a.slice(1)) - parseFloat(b.slice(1)));
    return pbins.map((pbin) => {
      const entry = { pbin, label: binLabel(pbin.replace(/[[)]/g, '').replace(', ', '-')) };
      for (const side of FLOW_SIDES) {
        const row = rows.find((r) => r.pbin === pbin && r.side === side.value);
        if (!row) continue;
        entry[side.value] = row.y_minus_p;
        entry[`${side.value}_lo`] = row.lo;
        entry[`${side.value}_hi`] = row.hi;
        entry[`${side.value}_n`] = row.n;
      }
      return entry;
    });
  }, [byPrice.rows, fam, split, flow]);

  const statusOf = (table, rows) => (table.loading ? 'loading' : table.error ? 'error' : rows.length ? 'ready' : 'empty');
  const flowName = FLOW_FEATURES.find((feature) => feature.value === flow)?.label ?? flow;


  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 items-start">
      <ChartCard
        title="One feature at a time"
        subtitle={`Log-odds shift per 1 SD, at the same price · ${famLabel(fam)} · ${splitLabel(split)} · 95% CI`}
        status={statusOf(effects, effectRows)}
        height={Math.max(260, effectRows.length * 26 + 44)}
        error={effects.error}
        onRetry={effects.refetch}
        takeaway={readEffects(effectRows)}
        table={effectRows.length ? {
          rowKey: (row) => row.feature,
          rows: effectRows,
          columns: [
            { key: 'label', label: 'Feature' },
            { key: 'beta', label: 'β per SD', align: 'right', render: (row) => `${fixedText(row.beta, 3)} [${fixedText(row.lo, 3)}, ${fixedText(row.hi, 3)}]` },
            { key: 'z', label: 'z', align: 'right', render: (row) => fixedText(row.z, 1) },
            { key: 'nonzero_share', label: 'Non-zero', align: 'right', headerTitle: 'The share of rows where the feature is not zero', render: (row) => formatPercent(row.nonzero_share, { digits: 0 }) },
          ],
        } : null}
        note="A positive β — more of this flow toward outcome 1 means outcome 1 happens more often than the price implies. Skilled = the top 5% by skill score; CIs clustered by event."
      >
        <DotWhiskerChart
          name="β per SD"
          data={effectRows.map((row) => ({ label: row.label, value: row.beta, lo: row.lo, hi: row.hi, n: row.n }))}
          valueFormat={(value) => fixedText(value, 2)}
          reference={{ value: 0 }}
          labelWidth={220}
        />
      </ChartCard>

      <ChartCard
        title="Without a model: price and flow direction"
        subtitle={`Realized frequency − price, pp, by price bin · ${flowName} · ${famLabel(fam)} · ${splitLabel(split)}`}
        actions={(
          <FilterSelect
            label="Flow"
            value={flow}
            onChange={setFlow}
            options={PRICE_FLOWS.map((value) => ({ value, label: FLOW_FEATURES.find((feature) => feature.value === value)?.label ?? value }))}
            width={250}
          />
        )}
        status={statusOf(byPrice, bins)}
        height={320}
        error={byPrice.error}
        onRetry={byPrice.refetch}
        emptyTitle="No data for this selection"
        takeaway={readByPrice(bins)}
        table={bins.length ? {
          rowKey: (row) => row.pbin,
          rows: bins,
          columns: [
            { key: 'label', label: 'Price' },
            ...FLOW_SIDES.map((side) => ({
              key: side.value,
              label: side.label,
              align: 'right',
              render: (row) => (row[side.value] === undefined ? '—' : `${formatPp(row[side.value], { signed: true })} · n ${formatNumber(row[`${side.value}_n`], { compact: true })}`),
            })),
          ],
        } : null}
        note="Negative — the outcome happens less often than the price implies (the price is too high). Bands — 95% CI."
      >
        <LineChart
          data={bins}
          xKey="label"
          series={FLOW_SIDES.map((side) => ({ key: side.value, name: side.label, colorIndex: side.colorIndex, band: { lo: `${side.value}_lo`, hi: `${side.value}_hi` } }))}
          yFormat={(value) => formatPp(value, { digits: 0, signed: true })}
          reference={{ y: 0 }}
          curve="linear"
          dots
        />
      </ChartCard>
    </div>
  );
}
