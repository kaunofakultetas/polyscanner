// -----------------------------------------------------------
//  [*] Test support — what a research chart is handed
//
//  Under jsdom a chart draws nothing (its ResponsiveContainer
//  measures 0 × 0), yet some of a section's behaviour lives
//  only in what it hands its chart: which rows are plotted,
//  in which order, with which bounds and colors. A test file
//  about that mocks the chart components with chartStub —
//  each then renders its props (functions dropped) as JSON in
//  a <pre> tagged with the chart's kind — and reads them back
//  per card with chartIn. Every other test file renders the
//  real charts.
//
//  Split into:
//
//    chartStub — the module a chart component is mocked with
//    chartIn   — the props of a card's chart of a kind
//
//  Used by:
//    - the charts tests of the calibration, smart-money and
//      trader taxonomy pages
// -----------------------------------------------------------







// -----------------------------------------------------------
// chartStub
// -----------------------------------------------------------
//
// A stand-in module for the chart component `kind`: its
// default export renders the props it gets as JSON (data,
// series, bounds, reference — the formatters left out) in a
// pre element tagged with the chart's kind, the last render
// replacing the one before.
//
// Used by:
//   - the vi.mock factories of the charts tests
// -----------------------------------------------------------

export function chartStub(kind) {
  return {
    default: function ChartStub(props) {
      return <pre data-chart={kind}>{JSON.stringify(props)}</pre>;
    },
  };
}







// -----------------------------------------------------------
// chartIn
// -----------------------------------------------------------
//
// The props the chart of kind `kind` inside `panel` (a card's
// section element) was last rendered with, parsed back;
// throws when the card holds no such chart.
//
// Used by:
//   - the charts tests
// -----------------------------------------------------------

export function chartIn(panel, kind) {
  const pre = panel.querySelector(`pre[data-chart="${kind}"]`);
  if (!pre) throw new Error(`no ${kind} in the card`);
  return JSON.parse(pre.textContent);
}
