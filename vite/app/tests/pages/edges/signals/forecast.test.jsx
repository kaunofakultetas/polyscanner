// -----------------------------------------------------------
//  [*] Tests — Signals: ForecastSection, what each layer adds
//  to the forecast
//
//  The section against the backend double, fed the page
//  root's robustness table through the real result-table hook
//  and reading metrics_overall and metrics_pricebin itself:
//  the model ladder (price → recalibrated price → + the
//  market's tape → + wallet flow) for the page's family ×
//  period, read as the full model against the recalibrated
//  price and the flow's own part beyond price + tape (from
//  the robustness refit when there is one, else the two
//  log-losses' difference), with AUC, Brier, ECE and the
//  calibration slope in the table view; the second card's
//  two views — the flow's increment per category (the best
//  one and how many are not significant) and the full
//  model's gain per price bin (largest where the price is
//  worst calibrated); the empty, loading and failed cards;
//  and the backend contracts of the two tables the section
//  reads itself (robustness's runs on the whole page).
// -----------------------------------------------------------

import { beforeEach, describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../../support/render';
import { given } from '../../../support/backend/server';
import { RESULT_TABLES } from '../../../support/backend/edges';
import { describeEndpointContract, expectQueryError, SAYS } from '../../../support/backend/contract';
import { ResultTable, answerTable, card, findCard, openTable, quietCharts, tableHeaders, tableRows } from '../../../support/f/edges';
import ForecastSection from '@/systemPages/AdminPages/Edges/Signals/ForecastSection/ForecastSection';


// The cards' titles — the second one per view
const LADDER = 'Model ladder';
const BY_CATEGORY = 'Where the flow helps: by category';
const BY_PRICE = 'Where the model helps: by price';

// The R TEST takeaways
const LADDER_TAKEAWAY = 'Full model: log-loss 0.3115 vs 0.3214 for the recalibrated price (−3.09%); the flow\'s own part beyond price and tape: −0.0024 [−0.0029, −0.0019] (−0.75%).';
const CATEGORY_TAKEAWAY = 'The flow helps most in "Sports": −0.0055 [−0.0066, −0.0043]; in 2 of 3 categories it is not significant.';
const PRICE_TAKEAWAY = 'The largest gain is when the price is 85–95¢: −0.0768 (−13.90%); that is where the price is worst calibrated.';







// -----------------------------------------------------------
// renderForecast
// -----------------------------------------------------------
//
// The section as the page root mounts it — the root's
// robustness table fetched with the app's own hook and
// handed down — for the family and period the test gives.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderForecast(fam = 'R', split = 'test') {
  return renderPage(
    <ResultTable study="signals" name="robustness">{(robustness) => <ForecastSection filters={{ fam, split }} robustness={robustness} />}</ResultTable>,
    { route: '/edges/signals' },
  );
}







// -----------------------------------------------------------
// The model ladder
// -----------------------------------------------------------
//
// Each layer's Δ log-loss against the recalibrated price.
// -----------------------------------------------------------

describe('ForecastSection — the model ladder', () => {

  beforeEach(() => quietCharts());


  it('reads the full model against the recalibrated price and the flow\'s own part with its CI', async () => {
    renderForecast();
    const ladder = await findCard(LADDER);
    expect(await within(ladder).findByText(LADDER_TAKEAWAY)).toBeInTheDocument();
    expect(within(ladder).getByText('Δ log-loss vs the recalibrated price · R — daily scans · TEST · lower is better · 95% CI')).toBeInTheDocument();
    expect(within(ladder).getByText('Tape — the market\'s own trade metadata (volume, momentum, spread, age); flow — the wallets\' positions and flows. 967,398 rows, 163,338 markets.')).toBeInTheDocument();
  });


  it('lists every rung with its log-loss, Δ, AUC, Brier, ECE and calibration slope — the baseline without a Δ', async () => {
    const { user } = renderForecast();
    const ladder = await findCard(LADDER);
    await within(ladder).findByText(LADDER_TAKEAWAY);
    const table = await openTable(user, ladder);
    expect(tableHeaders(table)).toEqual(['Model', 'Log-loss', 'Δ vs baseline', 'AUC', 'Brier', 'ECE', 'Slope']);
    expect(tableRows(table)).toEqual([
      ['Price', '0.3230', '+0.0016 [+0.0011, +0.0021]', '0.906', '0.1024', '0.0177', '0.85'],
      ['Recalibrated price (baseline)', '0.3214', '—', '0.906', '0.1021', '0.0169', '0.89'],
      ['Logistic: price + tape', '0.3172', '−0.0043 [−0.0051, −0.0034]', '0.907', '0.1013', '0.0117', '0.94'],
      ['Logistic: + flow', '0.3151', '−0.0063 [−0.0075, −0.0051]', '0.908', '0.1009', '0.0109', '0.97'],
      ['LightGBM: price + tape', '0.3139', '−0.0076 [−0.0086, −0.0066]', '0.908', '0.1006', '0.0107', '0.94'],
      ['LightGBM: + flow', '0.3115', '−0.0099 [−0.0111, −0.0088]', '0.909', '0.1000', '0.0107', '0.95'],
    ]);
  });


  it('follows the period, the note counting that period\'s rows', async () => {
    renderForecast('R', 'valid');
    const ladder = await findCard(LADDER);
    expect(await within(ladder).findByText('Full model: log-loss 0.2815 vs 0.2870 for the recalibrated price (−1.93%); the flow\'s own part beyond price and tape: −0.0010 [−0.0019, −0.0001] (−0.37%).')).toBeInTheDocument();
    expect(within(ladder).getByText(/ 735,860 rows, 74,882 markets\.$/)).toBeInTheDocument();
  });


  it('follows the family', async () => {
    renderForecast('T');
    expect(await screen.findByText('Full model: log-loss 0.2677 vs 0.2814 for the recalibrated price (−4.87%); the flow\'s own part beyond price and tape: −0.0027 [−0.0030, −0.0024] (−1.00%).')).toBeInTheDocument();
  });


  it('takes the flow\'s part from the two log-losses, without a CI, when robustness has no refit for it', async () => {
    answerTable('signals', 'robustness', (rows) => rows.filter((row) => !(row.fam === 'R' && row.variant === 'main' && row.split === 'test')));
    renderForecast();
    expect(await screen.findByText('Full model: log-loss 0.3115 vs 0.3214 for the recalibrated price (−3.09%); the flow\'s own part beyond price and tape: −0.0024.')).toBeInTheDocument();
  });


  it('says only the full model\'s gain when there is neither a refit nor the model without the flow', async () => {
    answerTable('signals', 'robustness', (rows) => rows.filter((row) => row.fam !== 'T'));
    renderForecast('T');
    expect(await screen.findByText('Full model: log-loss 0.2677 vs 0.2814 for the recalibrated price (−4.87%).')).toBeInTheDocument();
  });


  it('reads nothing without the baseline rung', async () => {
    answerTable('signals', 'metrics_overall', (rows) => rows.filter((row) => row.model !== 'recal'));
    renderForecast();
    const ladder = await findCard(LADDER);
    await within(ladder).findByRole('button', { name: 'Table' });
    expect(within(ladder).queryByText(/^Full model/)).toBeNull();
  });


  it('says "No data" for a family the ladder was not fitted for', async () => {
    renderForecast('U');
    const ladder = await findCard(LADDER);
    expect(await within(ladder).findByText('No data')).toBeInTheDocument();
    expect(within(ladder).getByText(/ — rows, — markets\.$/)).toBeInTheDocument();
  });


  // The loader writes a NaN metric as an empty cell
  it('writes a dash for a rung\'s empty AUC cell in the table view', async () => {
    answerTable('signals', 'metrics_overall', (rows) => rows.map((row) => (row.model === 'price' ? { ...row, auc: null } : row)));
    const { user } = renderForecast();
    const ladder = await findCard(LADDER);
    await within(ladder).findByText(LADDER_TAKEAWAY);
    await user.click(within(ladder).getByRole('button', { name: 'Table' }));
    expect(screen.queryByTestId('render-crashed')).toBeNull();
    expect(tableRows(within(ladder).getByRole('table'))[0]).toEqual(['Price', '0.3230', '+0.0016 [+0.0011, +0.0021]', '—', '0.1024', '0.0177', '0.85']);
  });


  // The loader writes an infinite log-loss as an empty cell
  it('writes a dash for an empty log-loss in the takeaway, and leaves the difference it is part of unwritten', async () => {
    answerTable('signals', 'robustness', (rows) => rows.filter((row) => !(row.fam === 'R' && row.variant === 'main' && row.split === 'test')));
    answerTable('signals', 'metrics_overall', (rows) => rows.map((row) => (row.model === 'gb_flow' ? { ...row, logloss: null } : row)));
    renderForecast();
    expect(await screen.findByText('Full model: log-loss — vs 0.3214 for the recalibrated price (−3.09%); the flow\'s own part beyond price and tape: —.')).toBeInTheDocument();
    expect(screen.queryByTestId('render-crashed')).toBeNull();
  });
});







// -----------------------------------------------------------
// Per category
// -----------------------------------------------------------
//
// The second card's default view: the flow's increment per
// category, from the robustness refits.
// -----------------------------------------------------------

describe('ForecastSection — where the flow helps, per category', () => {

  beforeEach(() => quietCharts());


  it('names the category it helps most and counts the ones it does not significantly', async () => {
    renderForecast();
    const second = await findCard(BY_CATEGORY);
    expect(await within(second).findByText(CATEGORY_TAKEAWAY)).toBeInTheDocument();
    expect(within(second).getByText('Flow contribution beyond price and tape · R — daily scans · TEST · 95% CI')).toBeInTheDocument();
    expect(within(second).getByRole('button', { name: 'By category' })).toHaveAttribute('aria-pressed', 'true');
  });


  it('lists the categories best first by their app-wide names — the freshness subsets left out', async () => {
    const { user } = renderForecast();
    const second = await findCard(BY_CATEGORY);
    await within(second).findByText(CATEGORY_TAKEAWAY);
    const table = await openTable(user, second);
    expect(tableHeaders(table)).toEqual(['Category', 'Rows', 'Δ log-loss', 'Relative']);
    expect(tableRows(table)).toEqual([
      ['Sports', '346,152', '−0.0055 [−0.0066, −0.0043]', '−1.13%'],
      ['Other crypto', '85,300', '−0.0005 [−0.0012, +0.0003]', '−0.23%'],
      ['Weather', '64,642', '+0.0001 [−0.0001, +0.0004]', '+0.06%'],
    ]);
  });


  it('says which families the category cut covers when it has none for the choice', async () => {
    renderForecast('T');
    const second = await findCard(BY_CATEGORY);
    expect(await within(second).findByText('No data for this selection')).toBeInTheDocument();
    expect(within(second).getByText('The category breakdown was computed for the R and T families.')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Per price bin
// -----------------------------------------------------------
//
// The second card's other view: the full model's gain per
// price bin, TEST only.
// -----------------------------------------------------------

describe('ForecastSection — where the model helps, per price bin', () => {

  beforeEach(() => quietCharts());


  it('names the bin with the largest gain — where the price is worst calibrated', async () => {
    const { user } = renderForecast();
    await findCard(BY_CATEGORY);
    await user.click(screen.getByRole('button', { name: 'By price' }));
    const second = card(BY_PRICE);
    expect(await within(second).findByText(PRICE_TAKEAWAY)).toBeInTheDocument();
    expect(within(second).getByText('Full model vs the recalibrated price · R — daily scans · TEST · 95% CI')).toBeInTheDocument();
  });


  it('lists the full model\'s bins by price in cents, the other models\' rows left out', async () => {
    const { user } = renderForecast();
    await findCard(BY_CATEGORY);
    await user.click(screen.getByRole('button', { name: 'By price' }));
    const second = card(BY_PRICE);
    await within(second).findByText(PRICE_TAKEAWAY);
    expect(tableRows(await openTable(user, second))).toEqual([
      ['0–5¢', '407,103', '−0.0030 [−0.0042, −0.0019]', '−4.64%'],
      ['35–65¢', '140,305', '−0.0030 [−0.0041, −0.0018]', '−0.44%'],
      ['85–95¢', '34,026', '−0.0768 [−0.0903, −0.0663]', '−13.90%'],
    ]);
  });


  it('keeps to TEST whatever the period says, and follows the family', async () => {
    const { user } = renderForecast('T', 'valid');
    await findCard(BY_CATEGORY);
    await user.click(screen.getByRole('button', { name: 'By price' }));
    expect(await within(card(BY_PRICE)).findByText('The largest gain is when the price is 85–95¢: −0.0612 (−10.88%); that is where the price is worst calibrated.')).toBeInTheDocument();
    expect(within(card(BY_PRICE)).getByText('Full model vs the recalibrated price · T — before the last trade · TEST · 95% CI')).toBeInTheDocument();
  });


  it('says "No data for this selection" for a family without bins, and goes back to the categories', async () => {
    const { user } = renderForecast('U');
    await findCard(BY_CATEGORY);
    await user.click(screen.getByRole('button', { name: 'By price' }));
    expect(await within(card(BY_PRICE)).findByText('No data for this selection')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'By category' }));
    expect(card(BY_CATEGORY)).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Loading and failures
// -----------------------------------------------------------
//
// Each card follows its own table — the second one the
// table its view shows.
// -----------------------------------------------------------

describe('ForecastSection — loading and failures', () => {

  beforeEach(() => quietCharts());


  it('holds the category card\'s spinner while the root\'s robustness table loads', async () => {
    given.hang('get', '/edges/signals/results/robustness');
    renderForecast();
    const second = await findCard(BY_CATEGORY);
    expect(await within(second).findByRole('progressbar')).toBeInTheDocument();
    expect(await within(card(LADDER)).findByText(/^Full model: log-loss 0\.3115 vs 0\.3214 for the recalibrated price \(−3\.09%\); the flow's own part beyond price and tape: −0\.0024\.$/)).toBeInTheDocument();
  });


  it('shows a failed price-bin read only in the price view', async () => {
    given.error('get', '/edges/signals/results/metrics_pricebin', 'internal server error', 500);
    const { user } = renderForecast();
    const second = await findCard(BY_CATEGORY);
    await within(second).findByText(CATEGORY_TAKEAWAY);
    expect(screen.queryByText(SAYS.server)).toBeNull();
    await user.click(screen.getByRole('button', { name: 'By price' }));
    expect(within(card(BY_PRICE)).getByRole('alert')).toHaveTextContent(SAYS.server);
  });


  it('shows a failed ladder read in the ladder card', async () => {
    given.error('get', '/edges/signals/results/metrics_overall', 'internal server error', 500);
    renderForecast();
    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
    expect(within(card(LADDER)).getByRole('alert')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Backend contracts
// -----------------------------------------------------------
//
// The ladder's table fails into the ladder card; the
// price-bin table into the second card's price view.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/edges/signals/results/metrics_overall',
  fixture: RESULT_TABLES['signals/metrics_overall'],
  route: '/edges/signals',
  render: () => { quietCharts(); renderForecast(); },
  chrome: () => card(LADDER),
  loaded: async () => { expect(await screen.findByText(LADDER_TAKEAWAY)).toBeInTheDocument(); },
  failed: expectQueryError,
  loading: () => within(card(LADDER)).getByRole('progressbar'),
});


describeEndpointContract({
  path: '/edges/signals/results/metrics_pricebin',
  fixture: RESULT_TABLES['signals/metrics_pricebin'],
  route: '/edges/signals',
  render: async () => {
    quietCharts();
    const { user } = renderForecast();
    await user.click(await screen.findByRole('button', { name: 'By price' }));
  },
  chrome: () => card(BY_PRICE),
  loaded: async () => { expect(await screen.findByText(PRICE_TAKEAWAY)).toBeInTheDocument(); },
  failed: expectQueryError,
  loading: () => within(card(BY_PRICE)).getByRole('progressbar'),
});
