// -----------------------------------------------------------
//  [*] CryptoUpDown — cryptoStats
//
//  The few numbers the crypto up/down page derives from the
//  study's tables — shared by the headline tiles (the page
//  root) and the sections that chart the same tables, so a
//  tile and its chart can never disagree:
//
//    FEE_HORIZONS  — the horizons fees_daily covers
//    MIN_DAY_FILLS — the daily fee-sample floor
//    REGIME_A_FROM / REGIME_B_FROM — the regime thresholds
//    weightedGap   — calibration error of a forecaster's bins
//    halfLife      — seconds until half a fair-value jump is priced
//    findTest      — one q5_test row by horizon / slice / D / W
//    periodLabel   — the sample split as printed
//    regimeStarts  — the fee regime dates per horizon
// -----------------------------------------------------------







// -----------------------------------------------------------
// FEE_HORIZONS
// -----------------------------------------------------------
//
// The horizons fees_daily has a series for, fastest first
// (1d fees are assumed by the study, not measured).
//
// Used by:
//   - regimeStarts, FeesSection
// -----------------------------------------------------------

export const FEE_HORIZONS = ['5m', '15m', '1h', '4h'];







// -----------------------------------------------------------
// MIN_DAY_FILLS
// -----------------------------------------------------------
//
// Days with fewer fully-exited wallet fills than this are too
// noisy to read a fee regime from (fees_daily.n).
//
// Used by:
//   - regimeStarts, FeesSection — the timeline
// -----------------------------------------------------------

export const MIN_DAY_FILLS = 50;







// -----------------------------------------------------------
// REGIME_A_FROM
// -----------------------------------------------------------
//
// med_over_a (the measured fee over the regime-A curve) from
// which a day reads as regime A — fee-free days sit near 0.
//
// Used by:
//   - regimeStarts (below)
// -----------------------------------------------------------

export const REGIME_A_FROM = 0.5;







// -----------------------------------------------------------
// REGIME_B_FROM
// -----------------------------------------------------------
//
// med_over_a from which a day reads as regime B (B / A is at
// least 2 at every price; A days sit at 1).
//
// Used by:
//   - regimeStarts, FeesSection — the month reading
// -----------------------------------------------------------

export const REGIME_B_FROM = 1.7;







// -----------------------------------------------------------
// weightedGap
// -----------------------------------------------------------
//
// The mean |realized − priced| of q1_calibration bins
// (mean_y vs mean_p), weighted by each bin's n; null for no
// bins.
//
// Used by:
//   - FairValueSection — the calibration takeaway
//   - CryptoUpDown — the "Market calibration" tile
// -----------------------------------------------------------

export function weightedGap(rows) {

  const total = rows.reduce((sum, row) => sum + row.n, 0);
  if (!total) return null;
  return rows.reduce((sum, row) => sum + row.n * Math.abs(row.mean_y - row.mean_p), 0) / total;
}







// -----------------------------------------------------------
// halfLife
// -----------------------------------------------------------
//
// From q2_event_response points of one horizon × period
// (lag_s, absorbed): the first second at which the absorbed
// share reaches 50 %, interpolated linearly with the second
// before; null when the curve never gets there or has no
// values (5m TRAIN has no market prices).
//
// Used by:
//   - LatencySection — the absorption takeaway
//   - CryptoUpDown — the half-life tile
// -----------------------------------------------------------

export function halfLife(rows) {

  const points = rows
    .filter((row) => row.absorbed !== null && row.absorbed !== undefined)
    .sort((a, b) => a.lag_s - b.lag_s);

  for (let i = 1; i < points.length; i += 1) {
    const [a, b] = [points[i - 1], points[i]];
    if (a.absorbed < 0.5 && b.absorbed >= 0.5) {
      return a.lag_s + (0.5 - a.absorbed) / (b.absorbed - a.absorbed) * (b.lag_s - a.lag_s);
    }
  }
  return null;
}







// -----------------------------------------------------------
// findTest
// -----------------------------------------------------------
//
// The q5_test row of a horizon, slice (ALL, or one asset=…
// or month=… slice), fill delay D and evidence window W (s)
// — or undefined. D = 4, W = 5 is the study's headline
// setting.
//
// Used by:
//   - RuleSection — every chart
//   - CryptoUpDown — the rule tile
// -----------------------------------------------------------

export function findTest(rows, horizon, slice, D = 4, W = 5) {
  return rows.find((row) => row.horizon === horizon && row.slice === slice && Number(row.D) === D && Number(row.W) === W);
}







// -----------------------------------------------------------
// periodLabel
// -----------------------------------------------------------
//
// The study's sample split as printed: "TEST" (out of sample,
// after the split date) or "TRAIN".
//
// Used by:
//   - FairValueSection, LatencySection, BiasSection,
//     WalletsSection — subtitles and takeaways
// -----------------------------------------------------------

export function periodLabel(period) {
  return period === 'test' ? 'TEST' : 'TRAIN';
}







// -----------------------------------------------------------
// regimeStarts
// -----------------------------------------------------------
//
// Per horizon: its first day in the data, the last fee-free
// day (null when it charged from its first day — 5m), the
// first day that reads as regime A and the first that reads
// as regime B (null when never reached). ISO dates compare
// as strings.
//
// Used by:
//   - FeesSection — the footer table and takeaway
//   - CryptoUpDown — the fee tile
// -----------------------------------------------------------

export function regimeStarts(rows) {
  return FEE_HORIZONS.map((horizon) => {
    const days = rows
      .filter((row) => row.horizon === horizon && row.n >= MIN_DAY_FILLS)
      .sort((a, b) => a.date.localeCompare(b.date));
    if (!days.length) return null;

    const firstA = days.find((row) => row.med_over_a >= REGIME_A_FROM);
    const firstB = days.find((row) => row.med_over_a >= REGIME_B_FROM);
    const charged = firstA ?? firstB;
    const lastFree = charged && days.filter((row) => row.date < charged.date && row.med_over_a < REGIME_A_FROM).pop();
    return {
      horizon,
      first: days[0].date,
      freeUntil: lastFree ? lastFree.date : null,
      a: firstA && (!firstB || firstA.date < firstB.date) ? firstA.date : null,
      b: firstB ? firstB.date : null,
    };
  }).filter(Boolean);
}
