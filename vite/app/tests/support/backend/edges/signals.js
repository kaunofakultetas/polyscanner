// -----------------------------------------------------------
//  [*] Test support — the signals study's result tables
//
//  The tables of the signals study — skill persistence, the
//  flow effects by price, the forecast metrics, freshness,
//  decay, the backtest and its robustness: each as its
//  name, the columns of its CSV in
//  research/signals/results/ and a handful of rows in their
//  range. edges.js turns them into the API's answers.
//
//  The rows are real rows of the study rounded to a few
//  digits (or values like them), chosen so the page's
//  headline setting — R daily scans, TEST — reads like the
//  study, the VALID period and the T family have a little of
//  their own, and the U family has what the study measured
//  for it (a backtest, no freshness split, no robustness).
//  The study also published its first, mistaken backtest
//  (backtest_summary_naive), which the page must never list.
//  Tables are listed by name, the order the API lists them
//  in; a walk-forward split named by its year alone ("2026")
//  is a number, as the loader parses it.
//
//  Used by:
//    - edges.js — RESULT_TABLES, the study's table list
//    - the signals page tests — the values they assert on
// -----------------------------------------------------------

// The columns of the wide tables, built row by row below
const BACKTEST_COLUMNS = [
  'fam', 'strategy', 'param', 'fresh', 'exec', 'fee', 'bets', 'events', 'staked', 'pnl', 'pnl_lo', 'pnl_hi', 'roi', 'roi_lo',
  'roi_hi', 'p_roi_le0', 'hit', 'mean_cost', 'edge_share', 'edge_share_lo', 'edge_share_hi', 'mean_trig', 'mean_edge', 'max_dd',
  'sharpe', 'turnover_30d', 'capacity_usd',
];

const DECAY_COLUMNS = [
  'domain', 'group', 'slice', 'weight', 'n', 'events', 'own', 'own_lo', 'own_hi',
  ...['1m', '5m', '15m', '1h', '6h', '24h'].flatMap((h) => [`drift_${h}`, `rem_${h}`, `rem_${h}_lo`, `rem_${h}_hi`, `absorbed_${h}`]),
  'half_life_s',
];

const METRICS_COLUMNS = [
  'model', 'n', 'n_mkt', 'base_rate', 'logloss', 'brier', 'auc', 'cal_slope', 'cal_icpt', 'ece', 'd_ll', 'd_ll_lo', 'd_ll_hi',
  'd_ll_rel', 'd_ll_p', 'd_brier', 'd_brier_lo', 'd_brier_hi', 'fam',
];







// -----------------------------------------------------------
// TABLES
// -----------------------------------------------------------
//
// The study's tables, each its name, its CSV's columns and
// its rows — by name, as the API lists them.
//
// Used by:
//   - edges.js — RESULT_TABLES
// -----------------------------------------------------------

export const TABLES = [
  ['backtest_equity',
    ['fam', 'strategy', 'date', 'cum_pnl', 'staked'],
    [
      ['R', 'flow:bench_token1', '2026-01-01', -718.13, 7781.68],
      ['R', 'flow:bench_token1', '2026-04-16', -585582.5, 547.58],
      ['R', 'flow:cnt_top', '2026-01-01', -512.4, 4120.0],
      ['R', 'flow:fl_top_24h', '2026-01-01', -2053.45, 2053.45],
      ['R', 'flow:fl_top_24h', '2026-04-16', -92862.77, 1493.99],
      ['R', 'model:recal', '2026-01-01', 197.86, 3586.6],
      ['R', 'model:recal', '2026-04-15', -241716.1, 7181.88],
      ['U', 'flow:fl_top_24h', '2026-04-15', -64226.74, 29004.25],
    ]],

  ['backtest_summary',
    BACKTEST_COLUMNS,
    [
      backtestRow('R', 'flow:bench_token1', 0.5, 'post', 0.0, { bets: 20591, events: 9883, staked: 2352401.0, roi: [-0.2418, -0.2788, -0.2011], edge: -0.0097, maxDd: 568980.75 }),
      backtestRow('R', 'flow:bench_token1', 0.5, 'post', 0.01, { bets: 20046, events: 9725, staked: 2291087.5, roi: [-0.2556, -0.2917, -0.2147], edge: -0.0133, maxDd: 585620.03 }),
      backtestRow('R', 'flow:bench_token2', 0.5, 'post', 0.01, { bets: 17615, events: 8810, staked: 1979578.13, roi: [-0.2101, -0.245, -0.1711], edge: -0.005, maxDd: 415979.34 }),
      backtestRow('R', 'flow:fl_top_24h', 10000.0, 'post', 0.0, { bets: 3801, events: 2210, staked: 822410.5, roi: [-0.1006, -0.1412, -0.0596], edge: -0.0061, maxDd: 85120.4 }),
      backtestRow('R', 'flow:fl_top_24h', 10000.0, 'post', 0.01, { bets: 3722, events: 2160, staked: 805468.06, roi: [-0.1153, -0.1553, -0.074], edge: -0.0071, maxDd: 94304.82 }),
      backtestRow('R', 'model:gb_flow', 0.15, 'post', 0.01, { bets: 14, events: 14, staked: 5903.24, roi: [-0.8754, -0.998, -0.3746], edge: -0.0192, maxDd: 5294.32 }),
      backtestRow('R', 'model:recal', 0.02, 'post', 0.01, { bets: 7851, events: 5120, staked: 1805014.98, roi: [-0.1339, -0.1807, -0.0814], edge: -0.009, maxDd: 252223.5 }),
      backtestRow('U', 'flow:bench_token1', 0.5, 'last', 0.01, { bets: 17212, events: 17212, staked: 3544960.0, roi: [-0.0708, -0.1027, -0.0413], edge: -0.0196, maxDd: 258676.44 }),
      backtestRow('U', 'flow:fl_top1_24h', 10000.0, 'last', 0.01, { bets: 28, events: 28, staked: 8514.02, roi: [0.1693, -0.1487, 0.4862], edge: 0.0641, maxDd: 523.14 }),
      backtestRow('U', 'flow:fl_top_24h', 500.0, 'last', 0.01, { bets: 8729, events: 8729, staked: 3069793.0, roi: [-0.0209, -0.037, -0.0042], edge: -0.0116, maxDd: 80310.2 }),
      backtestRow('U', 'model:recal', 0.02, 'last', 0.01, { bets: 12956, events: 12956, staked: 6432276.38, roi: [-0.0112, -0.0269, 0.0042], edge: -0.011, maxDd: 96753.45 }),
    ]],

  ['backtest_summary_naive',
    ['fam', 'strategy', 'param', 'exec', 'fee', 'bets', 'events', 'staked', 'pnl', 'pnl_lo', 'pnl_hi', 'roi', 'roi_lo', 'roi_hi', 'p_roi_le0', 'hit', 'mean_cost', 'mean_edge', 'max_dd', 'sharpe', 'turnover_30d', 'capacity_usd'],
    [
      ['R', 'flow:cnt_top', 10.0, 'post', 0.0, 7344, 3951, 914516.94, -206966.53, -248600.18, -169140.2, -0.2263, -0.2681, -0.1883, 1.0, 0.6209, 0.6257, null, 206966.75, -19.03, 2.62, 37296130.0],
      ['R', 'flow:cnt_top', 10.0, 'post', 0.01, 6180, 3680, 823063.13, -213247.95, -251939.91, -176240.92, -0.2591, -0.3038, -0.2149, 1.0, 0.5497, 0.5613, null, 213247.95, -19.63, 2.36, 35031816.0],
    ]],

  ['by_month',
    ['fam', 'month', 'increment', 'n', 'll_ref', 'd_ll', 'd_ll_lo', 'd_ll_hi', 'd_ll_rel'],
    [
      ['R', '2025-07', 'flow', 79496, 0.2529, -0.00113, -0.00397, 0.0023, -0.00447],
      ['R', '2025-10', 'flow', 137807, 0.3145, 0.000006, -0.00129, 0.00138, 0.000019],
      ['R', '2025-11', 'flow', 171656, 0.2933, -0.00127, -0.0023, -0.00014, -0.00431],
      ['R', '2026-01', 'flow', 284041, 0.3054, -0.00248, -0.0033, -0.00167, -0.00812],
      ['R', '2026-04', 'flow', 104600, 0.3505, -0.00211, -0.00294, -0.00139, -0.00602],
      ['T', '2025-11', 'flow', 65498, 0.3271, -0.00301, -0.00393, -0.00227, -0.00921],
      ['T', '2026-04', 'flow', 113025, 0.2601, -0.003, -0.00359, -0.00228, -0.01152],
    ]],

  ['decay',
    DECAY_COLUMNS,
    [
      decayRow('crypto_updown', 'control', 'all', 'trade', { n: 278231, events: 20622, own: [0.0004, -0.0023, 0.0027], rem: 0.0002, half: 2909.13 }),
      decayRow('crypto_updown', 'top', 'all', 'trade', { n: 664771, events: 21350, own: [0.0095, 0.0073, 0.0119], rem: 0.0004, half: 10.48 }),
      decayRow('main', 'bot', 'all', 'trade', { n: 2201800, events: 64652, own: [-0.0045, -0.0062, -0.0026], rem: -0.0009, half: null }),
      decayRow('main', 'control', 'all', 'trade', { n: 1009265, events: 58414, own: [-0.0046, -0.0059, -0.0034], rem: -0.0008, half: null }),
      decayRow('main', 'top', 'all', 'trade', { n: 2127542, events: 64634, own: [0.003368, 0.002422, 0.004379], rem: [0.0021, 0.001659, 0.0017, 0.001718, 0.0012, 0.001], half: 276.49 }),
      decayRow('main', 'top', 'all', 'usd', { n: 2127542, events: 64634, own: [0.0102, 0.0041, 0.0166], rem: 0.0031, half: 401.2 }),
      decayRow('main', 'top', 'cat=sports', 'trade', { n: 954300, events: 44378, own: [0.002267, 0.000779, 0.003853], rem: 0.0002, half: 9.35 }),
      decayRow('main', 'top', 'size=>=10k', 'trade', { n: 41210, events: 9120, own: [0.0051, 0.0012, 0.0093], rem: 0.0019, half: 1800.0 }),
    ]],

  ['flow_by_price',
    ['fam', 'flow', 'split', 'pbin', 'side', 'n', 'events', 'mean_p', 'mean_y', 'y_minus_p', 'lo', 'hi'],
    [
      ['R', 'fl_top_24h', 'test', '[0.0, 0.05)', 'none', 330902, 12199, 0.0117, 0.0144, 0.0027, 0.0011, 0.0046],
      ['R', 'fl_top_24h', 'test', '[0.35, 0.65)', 'buy', 10990, 5552, 0.5159, 0.5186, 0.0027, -0.014, 0.0185],
      ['R', 'fl_top_24h', 'test', '[0.35, 0.65)', 'none', 115405, 22901, 0.4948, 0.468, -0.0267, -0.0371, -0.0173],
      ['R', 'fl_top_24h', 'test', '[0.85, 0.95)', 'buy', 5869, 2384, 0.9046, 0.9019, -0.0028, -0.018, 0.0108],
      ['R', 'fl_top_24h', 'test', '[0.85, 0.95)', 'none', 26959, 5241, 0.9047, 0.7653, -0.1394, -0.157, -0.1209],
      ['R', 'fl_top_24h', 'test', '[0.85, 0.95)', 'sell', 1198, 698, 0.9028, 0.8114, -0.0914, -0.1242, -0.0626],
      ['R', 'whale_24h', 'test', '[0.35, 0.65)', 'buy', 900, 600, 0.51, 0.5, -0.01, -0.05, 0.03],
      ['R', 'whale_24h', 'test', '[0.35, 0.65)', 'none', 140000, 25000, 0.495, 0.47, -0.025, -0.035, -0.015],
      ['T', 'fl_top_24h', 'test', '[0.85, 0.95)', 'none', 21003, 4410, 0.9041, 0.7911, -0.113, -0.1312, -0.0951],
    ]],

  ['flow_effects',
    ['fam', 'split', 'feature', 'n', 'beta', 'lo', 'hi', 'z', 'nonzero_share'],
    [
      ['R', 'test', 'fl_top_24h', 967398, 0.028123, 0.012463, 0.043783, 3.519854, 0.607396],
      ['R', 'test', 'imb_top_24h', 967398, 0.068303, 0.051808, 0.084797, 8.11617, 0.607396],
      ['R', 'test', 'fl_bot_24h', 967398, 0.015561, 0.006728, 0.024395, 3.452792, 0.5624],
      ['R', 'test', 'whale_24h', 967398, 0.004375, -0.005666, 0.014416, 0.853987, 0.023101],
      ['R', 'test', 'newf_24h', 967398, 0.001486, -0.008333, 0.011305, 0.296585, 0.443295],
      ['R', 'valid', 'imb_top_24h', 735860, 0.0512, 0.0301, 0.0723, 4.76, 0.58],
      ['T', 'test', 'fl_top_24h', 564263, 0.0731, 0.0512, 0.095, 6.54, 0.88],
    ]],

  ['freshness',
    ['fam', 'split', 'stale', 'share', 'increment', 'n', 'll_ref', 'd_ll', 'd_ll_lo', 'd_ll_hi', 'd_ll_rel'],
    [
      ['R', 'test', '1h-24h', 0.475009, 'flow', 459523, 0.29841, -0.000785, -0.001026, -0.000512, -0.002629],
      ['R', 'test', '1h-24h', 0.475009, 'meta', 459523, 0.302569, -0.004159, -0.004683, -0.003666, -0.013746],
      ['R', 'test', '1h-24h', 0.475009, 'total', 459523, 0.302569, -0.004944, -0.005472, -0.004406, -0.016339],
      ['R', 'test', '5m-1h', 0.182657, 'flow', 176702, 0.300926, 0.000173, -0.000142, 0.000533, 0.000575],
      ['R', 'test', '5m-1h', 0.182657, 'meta', 176702, 0.302608, -0.001682, -0.002281, -0.00108, -0.005559],
      ['R', 'test', '5m-1h', 0.182657, 'total', 176702, 0.302608, -0.001509, -0.00208, -0.00087, -0.004988],
      ['R', 'test', '<=5m', 0.06553, 'flow', 63394, 0.324857, 0.000459, 0.000095, 0.000932, 0.001411],
      ['R', 'test', '<=5m', 0.06553, 'meta', 63394, 0.326287, -0.00143, -0.002064, -0.000745, -0.004382],
      ['R', 'test', '<=5m', 0.06553, 'total', 63394, 0.326287, -0.000971, -0.001763, -0.000259, -0.002977],
      ['R', 'test', '>24h', 0.276803, 'flow', 267779, 0.346302, -0.007368, -0.008777, -0.005954, -0.021277],
      ['R', 'test', '>24h', 0.276803, 'meta', 267779, 0.365091, -0.018788, -0.022259, -0.015593, -0.051462],
      ['R', 'test', '>24h', 0.276803, 'total', 267779, 0.365091, -0.026157, -0.030223, -0.021923, -0.071644],
      ['R', 'valid', '<=5m', 0.047066, 'flow', 34634, 0.32232, 0.000693, -0.000253, 0.001601, 0.002149],
      ['R', 'valid', '>24h', 0.346062, 'flow', 254653, 0.24107, -0.002401, -0.004638, -0.000496, -0.009958],
      ['T', 'test', '<=5m', 0.0712, 'flow', 40177, 0.3011, 0.000312, -0.000208, 0.000831, 0.001036],
      ['T', 'test', '>24h', 0.2412, 'flow', 136098, 0.3302, -0.005512, -0.006703, -0.004321, -0.016693],
    ]],

  ['metrics_overall',
    ['split', ...METRICS_COLUMNS],
    [
      ['test', 'price', 967398, 163338, 0.238253, 0.323022, 0.102386, 0.906242, 0.850257, -0.18726, 0.017745, 0.001585, 0.00108, 0.002098, 0.00493, 0.0, 0.000276, 0.000063, 0.000455, 'R'],
      ['test', 'recal', 967398, 163338, 0.238253, 0.321437, 0.10211, 0.906241, 0.887384, -0.033771, 0.01691, null, null, null, null, null, null, null, null, 'R'],
      ['test', 'lr_meta', 967398, 163338, 0.238253, 0.317169, 0.101269, 0.907066, 0.944969, -0.002582, 0.011719, -0.004268, -0.005073, -0.003432, -0.013277, 0.0, -0.000841, -0.001006, -0.000682, 'R'],
      ['test', 'lr_flow', 967398, 163338, 0.238253, 0.315129, 0.100901, 0.907586, 0.968992, 0.008903, 0.010929, -0.006308, -0.007471, -0.005057, -0.019625, 0.0, -0.001209, -0.001509, -0.000913, 'R'],
      ['test', 'gb_meta', 967398, 163338, 0.238253, 0.31386, 0.100552, 0.908474, 0.94052, -0.009417, 0.010721, -0.007577, -0.008587, -0.006644, -0.023573, 0.0, -0.001558, -0.00177, -0.00136, 'R'],
      ['test', 'gb_flow', 967398, 163338, 0.238253, 0.311509, 0.100009, 0.909188, 0.948518, 0.00335, 0.010651, -0.009928, -0.011145, -0.008804, -0.030886, 0.0, -0.002101, -0.002344, -0.001819, 'R'],
      ['valid', 'recal', 735860, 74882, 0.208864, 0.287036, 0.089511, 0.918148, 0.906397, 0.024882, 0.01516, null, null, null, null, null, null, null, null, 'R'],
      ['valid', 'gb_meta', 735860, 74882, 0.208864, 0.282554, 0.088797, 0.918234, 0.963128, 0.081536, 0.009973, -0.004482, -0.006767, -0.002172, -0.015614, 0.0, -0.000714, -0.001173, -0.000324, 'R'],
      ['valid', 'gb_flow', 735860, 74882, 0.208864, 0.281509, 0.088612, 0.918704, 0.964199, 0.079564, 0.009904, -0.005528, -0.007814, -0.00358, -0.019257, 0.0, -0.0009, -0.001325, -0.000502, 'R'],
      ['test', 'recal', 564263, 257057, 0.334353, 0.281437, 0.091964, 0.941431, 1.003278, 0.027677, 0.006431, null, null, null, null, null, null, null, null, 'T'],
      ['test', 'gb_flow', 564263, 257057, 0.334353, 0.267719, 0.088102, 0.947712, 1.010934, 0.011382, 0.005912, -0.013718, -0.014702, -0.012755, -0.048743, 0.0, -0.003862, -0.004101, -0.003617, 'T'],
    ]],

  ['metrics_pricebin',
    ['pbin', ...METRICS_COLUMNS],
    [
      ['[0.0, 0.05)', 'gb_flow', 407103, 61816, 0.013215, 0.061013, 0.012563, 0.814382, 1.378407, 1.415319, 0.002855, -0.002971, -0.004187, -0.00193, -0.046435, 0.0, -0.000285, -0.000447, -0.000168, 'R'],
      ['[0.35, 0.65)', 'gb_flow', 140305, 53257, 0.471965, 0.678362, 0.242681, 0.593717, 1.00052, 0.036079, 0.010499, -0.003023, -0.004103, -0.001828, -0.004437, 0.0, -0.001468, -0.001986, -0.000977, 'R'],
      ['[0.85, 0.95)', 'gb_meta', 34026, 9644, 0.790425, 0.500848, 0.161296, 0.669007, 1.40191, -1.196357, 0.069865, -0.051861, -0.061996, -0.044761, -0.09383, 0.0, -0.013022, -0.015542, -0.011035, 'R'],
      ['[0.85, 0.95)', 'gb_flow', 34026, 9644, 0.790425, 0.475904, 0.153724, 0.725652, 1.512468, -1.245269, 0.062818, -0.076805, -0.090277, -0.066309, -0.138961, 0.0, -0.020594, -0.024416, -0.017864, 'R'],
      ['[0.85, 0.95)', 'gb_flow', 21003, 6120, 0.774102, 0.501223, 0.162415, 0.701288, 1.402177, -1.012342, 0.058811, -0.061204, -0.073318, -0.050127, -0.108811, 0.0, -0.015803, -0.018922, -0.012844, 'T'],
    ]],

  ['robustness',
    ['fam', 'variant', 'split', 'ref', 'n', 'll_ref', 'll', 'd_ll', 'd_ll_lo', 'd_ll_hi', 'd_ll_rel', 'p_boot'],
    [
      ['R', 'main', 'valid', 'gb_meta', 735860, 0.282554, 0.281509, -0.001046, -0.001901, -0.000123, -0.003701, 0.023333],
      ['R', 'main', 'test', 'gb_meta', 967398, 0.31386, 0.311509, -0.002351, -0.002879, -0.001886, -0.007489, 0.0],
      ['R', 'main', 'test', 'recal', 967398, 0.321437, 0.311509, -0.009928, -0.011145, -0.008804, -0.030886, 0.0],
      ['R', 'main:crypto_other', 'test', 'gb_meta', 85300, 0.205121, 0.204656, -0.000465, -0.001229, 0.00034, -0.002268, 0.136667],
      ['R', 'main:sports', 'test', 'gb_meta', 346152, 0.484685, 0.479218, -0.005466, -0.006637, -0.004254, -0.011278, 0.0],
      ['R', 'main:weather', 'test', 'gb_meta', 64642, 0.212592, 0.212721, 0.000129, -0.00009, 0.000389, 0.000606, 0.12],
      ['R', 'main:fresh<=300s', 'test', 'gb_meta', 63394, 0.324857, 0.325316, 0.000459, 0.000047, 0.000888, 0.001411, 0.006667],
      ['R', 'set=top1', 'test', 'gb_meta', 967398, 0.31386, 0.313622, -0.000238, -0.000617, 0.000136, -0.000758, 0.12],
      ['R', 'only=generic', 'test', 'gb_meta', 967398, 0.31386, 0.314717, 0.000858, 0.000484, 0.00126, 0.002733, 0.0],
      ['R', 'wf=2025H1', '2025H1', 'gb_meta', 291588, 0.259903, 0.260971, 0.001067, -0.00004, 0.002241, 0.004106, 0.03],
      ['R', 'wf=2026', 2026, 'gb_meta', 967398, 0.313737, 0.311868, -0.001869, -0.002368, -0.0014, -0.005959, 0.0],
      ['T', 'main', 'test', 'gb_meta', 564263, 0.270422, 0.267719, -0.002703, -0.00299, -0.002377, -0.009995, 0.0],
    ]],

  ['skill_persistence',
    ['split', 'v0', 'cap', 'n_min', 'eligible', 'active_after', 'top1_roi', 'top1_vol_m', 'top5_roi', 'top5_vol_m', 'bot5_roi', 'bot5_vol_m', 'all_roi', 'all_vol_m', 'spearman'],
    [
      ['2024-01-01', 1000.0, 0.0, 5, 1740, 904, -0.074367, 0.215121, -0.009083, 2.210609, -0.043912, 1.723148, 0.008338, 68.783254, 0.094707],
      ['2024-01-01', 100000.0, 1.0, 10, 927, 571, 0.010978, 2.21018, 0.00891, 32.832345, -0.011526, 5.590702, 0.009464, 65.441592, 0.120557],
      ['2024-07-01', 1000.0, 0.0, 5, 8345, 6103, -0.01994, 12.989135, 0.012649, 107.20527, -0.004638, 25.820296, 0.015651, 749.109896, 0.130579],
      ['2024-07-01', 100000.0, 1.0, 10, 3429, 2598, 0.018015, 70.192453, 0.031415, 349.194709, -0.015434, 54.356238, 0.019711, 672.627393, 0.136481],
      ['2025-01-01', 1000.0, 0.0, 5, 257193, 168271, -0.0297, 32.824638, 0.009033, 436.37874, -0.014801, 152.82595, 0.003006, 2284.219104, 0.052331],
      ['2025-01-01', 100000.0, 1.0, 10, 135928, 92689, 0.013751, 466.651094, 0.008418, 1249.876743, -0.00492, 531.182034, 0.004134, 2115.470002, 0.072887],
    ]],

  ['skill_thresholds',
    ['dom', 'skill_q05', 'skill_q10', 'skill_q50', 'skill_q90', 'skill_q95', 'skill_q99', 'trades_q99', 'maker_share_q50', 'maker_share_q90', 'two_share_q50', 'two_share_q90', 'train_wallet_weeks', 'train_wallets', 'all_wallet_weeks', 'all_wallets'],
    [
      ['main', -0.003972, -0.001043, -0.000042, 0.000302, 0.001257, 0.017704, 1390.0, 0.269159, 0.617284, 0.847276, 0.998887, 6267150, 356931, 19833752, 803872],
      ['ud', -0.019475, -0.008557, -0.000137, 0.002159, 0.00674, 0.035332, 18693.82, 0.375024, 0.873782, 0.504847, 0.857439, 94399, 12798, 1513419, 211364],
    ]],
];







// -----------------------------------------------------------
// round
// -----------------------------------------------------------
//
// A derived cell rounded to six decimals, the way the study
// writes its own — so a builder's arithmetic never leaves a
// binary tail in a fixture.
//
// Used by:
//   - backtestRow, decayRow (below)
// -----------------------------------------------------------

function round(value) {
  return Math.round(value * 1e6) / 1e6;
}







// -----------------------------------------------------------
// backtestRow
// -----------------------------------------------------------
//
// One backtest_summary row: the family, the rule and its
// parameter, the execution and the fee, the bets and events,
// the stake, the ROI with its CI, the edge per share and the
// largest drawdown. The PnL and its CI follow from the stake
// and the ROI; model rules carry their mean trigger and edge,
// flow rules leave them empty, as the study does.
//
// Used by:
//   - TABLES (above) — backtest_summary
// -----------------------------------------------------------

function backtestRow(fam, strategy, param, exec, fee, { bets, events, staked, roi, edge, maxDd }) {

  const [value, lo, hi] = roi;
  const model = strategy.startsWith('model:');
  return [
    fam, strategy, param, 300, exec, fee, bets, events, staked, round(staked * value), round(staked * lo), round(staked * hi),
    value, lo, hi, hi < 0 ? 1.0 : 0.42, 0.41, 0.36, edge, round(edge - 0.005), round(edge + 0.005),
    model ? 0.31 : null, model ? 0.06 : null, maxDd, round(value * 80), 4.2, 75000000.0,
  ];
}







// -----------------------------------------------------------
// decayRow
// -----------------------------------------------------------
//
// One decay row: the domain, the group, the slice and the
// weighting, the fills and events, the edge at the trade's
// own price with its CI, the edge left to a follower after
// 1 min … 24 h (one value for every horizon, or six) and the
// half-life. Each horizon's drift is what the price moved
// meanwhile, its CI a fixed half-width around the remaining
// edge, its absorbed share filled only where the own edge is
// positive — empty elsewhere, like the study's.
//
// Used by:
//   - TABLES (above) — decay
// -----------------------------------------------------------

function decayRow(domain, group, slice, weight, { n, events, own, rem, half }) {

  const [value, lo, hi] = own;
  const remaining = Array.isArray(rem) ? rem : Array(6).fill(rem);
  return [
    domain, group, slice, weight, n, events, value, lo, hi,
    ...remaining.flatMap((left) => [round(value - left), left, round(left - 0.0009), round(left + 0.0009), value > 0 ? round(1 - left / value) : null]),
    half,
  ];
}
