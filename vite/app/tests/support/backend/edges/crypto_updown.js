// -----------------------------------------------------------
//  [*] Test support — the crypto_updown study's result tables
//
//  The tables of the crypto up/down study — the market
//  against the Binance fair value, the blend, the latency
//  and stale fills, the fee regimes, the biases, the
//  wallets and the validation of the feed: each as its
//  name, the columns of its CSV in
//  research/crypto_updown/results/ and a handful of rows in
//  their range. edges.js turns them into the API's answers.
//
//  The rows are real rows of the study rounded to a few
//  digits (or values like them), chosen so the page's
//  default setting — 15 min windows, TEST — reads like the
//  study, and so every other horizon and the TRAIN period
//  have something of their own to show or a gap to report:
//  5 min windows have no TRAIN prices, 1 d has no fee
//  series, the 4 h horizon is missing from the bias tables.
//  Tables are listed by name, the order the API lists them
//  in. Cells follow the loader: integers and floats as
//  numbers, empty cells as null, everything else as text
//  ("True" / "False" stay text).
//
//  Used by:
//    - edges.js — RESULT_TABLES, the study's table list
//    - the crypto up/down page tests — the values they
//      assert on
// -----------------------------------------------------------

import { WALLET_MAKER } from '../fixtures';


// The invented wallets of the named-wallet lists besides the
// fixtures' market maker
const WALLET_RUNNER = `0x${'1e'.repeat(20)}`;
const WALLET_TAILER = `0x${'2f'.repeat(20)}`;
const WALLET_BURST = `0x${'3a'.repeat(20)}`;

// The columns of the wide tables, built row by row below
const Q5_COLUMNS = [
  'horizon', 'slice', 'D', 'W', 'n_trades', 'n_days', 'usd_cost', 'usd_per_day', 'hit_rate', 'mean_price', 'edge_fv_per_usd',
  'pnl_per_usd', 'lo', 'hi', 'pnl_usd', 'pnl_per_trade_eqw', 'eqw_lo', 'eqw_hi', 'top1pct_pnl_share', 'pnl_per_usd_ex_top1pct',
  'net0', 'net0_lo', 'net0_hi', 'net1', 'net1_lo', 'net1_hi', 'net2', 'net2_lo', 'net2_hi', 'net3', 'net3_lo', 'net3_hi',
  'net_curve', 'net_curve_lo', 'net_curve_hi', 'fee_sched_mean', 'net_sched', 'net_sched_lo', 'net_sched_hi',
];

const WALLET_COLUMNS = [
  'address', 'usd_vol', 'usd_maker', 'n_markets', 'pnl', 'usd_vol_resolved', 'first_epoch', 'last_epoch', 'usd_vol_train',
  'pnl_train', 'usd_vol_test', 'pnl_test', 'pnl_maker', 'pnl_taker', 'share_pre', 'share_early', 'share_late', 'share_post',
  'share_extreme', 'share_pickoff_of_taker', 'fee_est', 'pnl_net', 'vol_rank', 'maker_share', 'pnl_per_usd', 'list', 'pnl_lo',
  'pnl_hi',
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
  ['coverage_tape',
    ['family', 'horizon', 'asset', 'month', 'n_markets', 'n_resolved', 'n_traded', 'n_maker_fills', 'n_taker_fills', 'usd_maker', 'median_usd_maker_per_market'],
    [
      ['hourly', '1h', 'BTC', '2026-02', 672, 672, 672, 5053729.0, 3459390.0, 97697833.23, 104439.6],
      ['updown', '15m', 'BTC', '2025-12', 2964, 2964, 2964, 20026732.0, 11306826.0, 224200972.55, 67369.85],
      ['updown', '15m', 'ETH', '2025-12', 2964, 2964, 2960, 6120400.0, 3870210.0, 61200400.1, 18400.5],
      ['updown', '15m', 'BTC', '2026-02', 2688, 2688, 2688, 34992416.0, 18970478.0, 304710335.16, 97358.1],
      ['updown', '5m', 'BTC', '2025-12', 3969, 3962, 0, 0.0, 0.0, 0.0, null],
      ['updown', '5m', 'BTC', '2026-02', 4889, 4889, 4888, 36507910.0, 18400385.0, 286142680.11, 51525.75],
    ]],

  ['fees_daily',
    ['horizon', 'day', 'n', 'med_over_a', 'c_b', 'zero_share', 'date'],
    [
      ['15m', 20345, 37, 0.0213, 0.00068, 0.573, '2025-09-14'],
      ['15m', 20346, 69, 0.0251, 0.00075, 0.452, '2025-09-15'],
      ['15m', 20459, 6192, 0.0271, 0.00065, 0.552, '2026-01-06'],
      ['15m', 20460, 10324, 1.009, 0.03002, 0.0066, '2026-01-07'],
      ['15m', 20542, 5877, 1.4376, 0.04043, 0.001, '2026-03-30'],
      ['15m', 20543, 5925, 2.7166, 0.07217, 0.0104, '2026-03-31'],
      ['1h', 20237, 120, 0.0312, 0.0007, 0.61, '2025-05-29'],
      ['1h', 20517, 1464, 0.028, 0.00062, 0.563, '2026-03-05'],
      ['1h', 20518, 3058, 1.0068, 0.02789, 0.0177, '2026-03-06'],
      ['1h', 20543, 1856, 3.1999, 0.07219, 0.0005, '2026-03-31'],
      ['4h', 20485, 64, 0.0221, 0.00051, 0.64, '2026-02-01'],
      ['4h', 20517, 410, 0.0311, 0.00072, 0.58, '2026-03-05'],
      ['4h', 20518, 702, 1.0102, 0.02801, 0.012, '2026-03-06'],
      ['4h', 20543, 655, 4.1792, 0.07224, 0.0008, '2026-03-31'],
      ['5m', 20495, 12, 0.9104, 0.0255, 0.083, '2026-02-11'],
      ['5m', 20496, 10908, 1.0084, 0.03017, 0.0044, '2026-02-12'],
      ['5m', 20542, 31354, 1.3972, 0.04, 0.0002, '2026-03-30'],
      ['5m', 20543, 29950, 2.6092, 0.07215, 0.0107, '2026-03-31'],
    ]],

  ['fees_residual_by_price',
    ['horizon', 'month', 'p_bucket', 'n', 'median_ratio', 'mean_p', 'curve'],
    [
      ['15m', '2025-12', '(0.45, 0.5]', 10718, 0.000245, 0.479, 0.01557],
      ['15m', '2025-12', '(0.5, 0.55]', 15903, 0.000238, 0.524, 0.01555],
      ['15m', '2026-02', '(0.45, 0.5]', 38789, 0.01565, 0.4791, 0.01557],
      ['15m', '2026-02', '(0.5, 0.55]', 36112, 0.015625, 0.5248, 0.01555],
      ['15m', '2026-03', '(0.45, 0.5]', 20000, 0.0221, 0.479, 0.01557],
      ['15m', '2026-03', '(0.5, 0.55]', 20000, 0.0219, 0.525, 0.01555],
      ['15m', '2026-04', '(0.1, 0.15]', 2639, 0.0632, 0.1273, 0.003087],
      ['15m', '2026-04', '(0.45, 0.5]', 13519, 0.038, 0.4779, 0.01556],
      ['15m', '2026-04', '(0.5, 0.55]', 11065, 0.0346, 0.5258, 0.01554],
      ['15m', '2026-04', '(0.85, 0.9]', 6728, 0.0094, 0.878, 0.002868],
      ['1h', '2026-04', '(0.45, 0.5]', 2858, 0.0378, 0.4785, 0.01557],
      ['1h', '2026-04', '(0.5, 0.55]', 3167, 0.0345, 0.5252, 0.01555],
    ]],

  ['q1_blend',
    ['horizon', 'fbucket', 'n_train', 'n_test', 'b0', 'b_mkt', 'se_mkt', 'b_fv', 'se_fv', 'test_ll_mkt', 'test_ll_fv', 'test_ll_blend', 'd_blend_vs_mkt', 'd_lo', 'd_hi'],
    [
      ['15m', 'early', 121425, 99301, 0.0002, 0.6119, 0.0404, 0.4105, 0.0341, 0.6185, 0.6148, 0.6128, -0.0056, -0.0073, -0.0039],
      ['15m', 'mid', 163052, 133461, -0.0142, 0.5369, 0.0414, 0.5012, 0.0383, 0.4477, 0.443, 0.4404, -0.0072, -0.0087, -0.0057],
      ['15m', 'late', 154110, 138843, -0.0656, 0.5351, 0.0356, 0.6116, 0.0381, 0.1966, 0.1931, 0.1877, -0.0089, -0.0118, -0.006],
      ['1d', 'late', 4394, 1414, -0.1477, 0.8044, 0.0756, 0.197, 0.0787, 0.211, 0.2117, 0.2056, -0.0054, -0.0112, 0.0015],
      ['1h', 'early', 53454, 22963, 0.0505, 0.577, 0.0462, 0.4643, 0.0455, 0.6149, 0.6103, 0.6107, -0.0042, -0.0065, -0.0021],
    ]],

  ['q1_calibration',
    ['horizon', 'period', 'bin', 'n', 'mean_p', 'mean_y', 'forecaster'],
    [
      ['15m', 'test', 0, 50000, 0.0127, 0.0141, 'p_mkt'],
      ['15m', 'test', 10, 20000, 0.5184, 0.5203, 'p_mkt'],
      ['15m', 'test', 19, 60000, 0.9847, 0.9858, 'p_mkt'],
      ['15m', 'test', 0, 60000, 0.0112, 0.0172, 'fv_cal'],
      ['15m', 'test', 10, 18000, 0.5228, 0.5225, 'fv_cal'],
      ['15m', 'test', 19, 60000, 0.9888, 0.9876, 'fv_cal'],
      ['15m', 'test', 10, 19500, 0.5201, 0.5203, 'fv_ewma'],
      ['15m', 'train', 10, 22000, 0.5187, 0.5186, 'p_mkt'],
      ['15m', 'train', 10, 21900, 0.5233, 0.5242, 'fv_cal'],
      ['1h', 'test', 10, 4315, 0.5188, 0.5015, 'p_mkt'],
      ['1h', 'test', 10, 4384, 0.5235, 0.5045, 'fv_cal'],
      ['5m', 'test', 10, 55500, 0.5181, 0.5212, 'p_mkt'],
      ['5m', 'test', 10, 58300, 0.5195, 0.5231, 'fv_cal'],
    ]],

  ['q1_residual_by_age',
    ['horizon', 'period', 'age_s', 'n', 'mean_abs_gap', 'slope', 'lo', 'hi'],
    [
      ['15m', 'test', '(0.0, 1.0]', 137862, 0.0409, 0.414, 0.34, 0.486],
      ['15m', 'test', '(1.0, 3.0]', 92546, 0.043, 0.436, 0.37, 0.504],
      ['15m', 'test', '(360.0, 1000000000.0]', 18000, 0.112, 0.97, 0.94, 1.0],
      ['15m', 'train', '(0.0, 1.0]', 126884, 0.0477, 0.389, 0.315, 0.464],
      ['5m', 'test', '(0.0, 1.0]', 420932, 0.0564, 0.386, 0.338, 0.435],
    ]],

  ['q1_scores',
    ['horizon', 'f', 'period', 'forecaster', 'n', 'logloss', 'brier', 'd_logloss_vs_mkt', 'd_lo', 'd_hi'],
    [
      ['15m', 0.1, 'test', 'fv_cal', 33969, 0.6535, 0.2308, -0.00509, -0.00804, -0.00207],
      ['15m', 'all', 'test', 'p_mkt', 371605, 0.3995, 0.1321, 0.0, 0.0, 0.0],
      ['15m', 'all', 'test', 'fv_cal', 371605, 0.3946, 0.13, -0.00496, -0.0074, -0.00246],
      ['15m', 'all', 'train', 'fv_cal', 438587, 0.4023, 0.1328, -0.00257, -0.00638, 0.001],
      ['1d', 'all', 'test', 'fv_cal', 3649, 0.411, 0.1369, -0.02846, -0.04392, -0.01379],
      ['1d', 'all', 'train', 'fv_cal', 12528, 0.4648, 0.1561, 0.03073, 0.02136, 0.0406],
      ['1h', 'all', 'test', 'fv_cal', 88766, 0.3729, 0.1231, -0.00646, -0.00987, -0.0024],
      ['1h', 'all', 'train', 'fv_cal', 191908, 0.4089, 0.1359, 0.00097, -0.00396, 0.00633],
      ['4h', 'all', 'test', 'fv_cal', 21336, 0.3973, 0.1329, -0.01523, -0.02092, -0.00962],
      ['4h', 'all', 'train', 'fv_cal', 21606, 0.3951, 0.1313, -0.03683, -0.0446, -0.03008],
      ['5m', 'all', 'test', 'fv_cal', 933251, 0.4307, 0.1421, -0.00118, -0.00422, 0.00166],
    ]],

  ['q2_event_response',
    ['horizon', 'period', 'lag_s', 'n_events', 'mean_jump', 'absorbed', 'abs_lo', 'abs_hi', 'gap', 'gap_lo', 'gap_hi'],
    [
      ['15m', 'test', -1, 82210, 0.1318, 0.017, 0.0147, 0.0186, 0.043, 0.0408, 0.0452],
      ['15m', 'test', 0, 82210, 0.1318, 0.026, 0.0236, 0.0292, 0.125, 0.124, 0.1263],
      ['15m', 'test', 1, 82210, 0.1318, 0.054, 0.0498, 0.0587, 0.1242, 0.1229, 0.1255],
      ['15m', 'test', 2, 82210, 0.1318, 0.134, 0.1266, 0.1414, 0.1149, 0.1135, 0.1163],
      ['15m', 'test', 3, 82210, 0.1318, 0.336, 0.3224, 0.3472, 0.0891, 0.0875, 0.0907],
      ['15m', 'test', 4, 82210, 0.1318, 0.599, 0.5825, 0.6136, 0.0548, 0.0529, 0.0567],
      ['15m', 'test', 6, 82210, 0.1318, 0.836, 0.82, 0.8498, 0.0242, 0.0226, 0.026],
      ['15m', 'test', 30, 82210, 0.1318, 0.932, 0.917, 0.9478, 0.0135, 0.0118, 0.0153],
      ['15m', 'train', 2, 100205, 0.1317, 0.099, 0.087, 0.1109, 0.1016, 0.0947, 0.1079],
      ['15m', 'train', 3, 100205, 0.1317, 0.217, 0.1971, 0.2374, 0.0876, 0.0817, 0.0932],
      ['15m', 'train', 4, 100205, 0.1317, 0.424, 0.3909, 0.4556, 0.0615, 0.0573, 0.0655],
      ['15m', 'train', 5, 100205, 0.1317, 0.619, 0.5732, 0.6655, 0.0365, 0.0337, 0.0395],
      ['15m', 'train', 6, 100205, 0.1317, 0.7, 0.6499, 0.7532, 0.0265, 0.0239, 0.0294],
      ['5m', 'test', -1, 190830, 0.1386, 0.019, 0.017, 0.021, 0.0354, 0.0327, 0.0379],
      ['5m', 'test', 0, 190830, 0.1386, 0.03, 0.0273, 0.0332, 0.1243, 0.1234, 0.1253],
      ['5m', 'test', 2, 190830, 0.1386, 0.154, 0.1481, 0.1602, 0.1124, 0.111, 0.1136],
      ['5m', 'test', 3, 190830, 0.1386, 0.371, 0.3614, 0.381, 0.0836, 0.0819, 0.0852],
      ['5m', 'test', 4, 190830, 0.1386, 0.636, 0.6222, 0.6483, 0.0479, 0.046, 0.0499],
      ['5m', 'test', 6, 190830, 0.1386, 0.844, 0.8304, 0.857, 0.0206, 0.0189, 0.0222],
      ['5m', 'test', 30, 190830, 0.1386, 0.961, 0.9481, 0.9735, 0.009, 0.0079, 0.0101],
      ['5m', 'train', 2, 3511, 0.139, null, null, null, null, null, null],
      ['5m', 'train', 4, 3511, 0.139, null, null, null, null, null, null],
    ]],

  ['q2_stale_fills',
    ['horizon', 'period', 'bucket', 'n_fills', 'usd_taker_cost', 'usd_per_day', 'median_price', 'edge_per_usd', 'edge_lo', 'edge_hi', 'pnl_per_usd', 'pnl_lo', 'pnl_hi', 'net_fee0', 'net_fee1', 'net_fee2', 'net_fee3'],
    [
      ['15m', 'test', '1-2s', 53591, 2840313.48, 37870.85, 0.5, 0.235, 0.2276, 0.2419, 0.2097, 0.1846, 0.2348, 0.2097, 0.1997, 0.1897, 0.1797],
      ['15m', 'test', '11-20s', 269940, 20889028.16, 278520.38, 0.5, 0.0364, 0.0313, 0.0414, 0.0136, -0.0006, 0.0281, 0.0136, 0.0036, -0.0064, -0.0164],
      ['15m', 'test', '3-4s', 71706, 7592651.98, 101235.36, 0.5012, 0.1459, 0.1403, 0.1511, 0.131, 0.114, 0.1481, 0.131, 0.121, 0.111, 0.101],
      ['15m', 'train', '1-2s', 53304, 3509770.17, 27635.99, 0.5, 0.2188, 0.2049, 0.2317, 0.241, 0.2155, 0.2671, 0.241, 0.231, 0.221, 0.211],
      ['5m', 'test', '1-2s', 126179, 9664290.88, 128857.21, 0.5021, 0.2186, 0.2129, 0.2238, 0.2186, 0.2058, 0.2304, 0.2186, 0.2086, 0.1986, 0.1886],
      ['5m', 'test', '11-20s', 627838, 69218967.35, 922919.56, 0.5019, 0.0194, 0.0158, 0.0233, 0.0023, -0.0044, 0.0086, 0.0023, -0.0077, -0.0177, -0.0277],
    ]],

  ['q3_dow',
    ['horizon', 'period', 'dow', 'n', 'p_up', 'p_up_lo', 'p_up_hi', 'n_open', 'mean_p_open', 'bias', 'bias_lo', 'bias_hi', 'd_logloss_vs_half', 'dll_lo', 'dll_hi'],
    [
      ['15m', 'test', 0, 5664.0, 0.5019, 0.4823, 0.5216, 4243.0, 0.4978, -0.0051, -0.0294, 0.0197, 0.0007, -0.0018, 0.0037],
      ['15m', 'test', 3, 4992.0, 0.4718, 0.4544, 0.4927, 3861.0, 0.5063, 0.0362, 0.0109, 0.0614, -0.0015, -0.004, 0.001],
      ['15m', 'test', 6, 5648.0, 0.5021, 0.4816, 0.5222, 4230.0, 0.5041, -0.0018, -0.026, 0.0224, 0.0004, -0.0021, 0.0029],
      ['15m', 'train', 0, 6399.0, 0.4873, 0.4721, 0.5003, 5528.0, 0.5019, 0.0106, -0.0049, 0.0261, 0.0002, -0.0023, 0.0027],
    ]],

  ['q3_hour',
    ['horizon', 'period', 'hour_et', 'n', 'p_up', 'p_up_lo', 'p_up_hi', 'n_open', 'mean_p_open', 'bias', 'bias_lo', 'bias_hi', 'd_logloss_vs_half', 'dll_lo', 'dll_hi'],
    [
      ['15m', 'test', 0, 1580.0, 0.4848, 0.4432, 0.5276, 1177.0, 0.5072, 0.0204, -0.0251, 0.0686, -0.0021, -0.0086, 0.0046],
      ['15m', 'test', 6, 1580.0, 0.4639, 0.4283, 0.5027, 1190.0, 0.4981, 0.0342, -0.0105, 0.0789, 0.0011, -0.0052, 0.0074],
      ['15m', 'test', 15, 1583.0, 0.5332, 0.4946, 0.5721, 1201.0, 0.5003, -0.0329, -0.0771, 0.0113, 0.0019, -0.0044, 0.0082],
      ['15m', 'test', 23, 1580.0, 0.457, 0.414, 0.494, 1168.0, 0.4994, 0.0424, -0.0023, 0.0871, 0.0026, -0.0037, 0.0089],
      ['15m', 'train', 0, 1880.0, 0.5011, 0.4701, 0.5321, 1590.0, 0.5003, -0.0008, -0.0421, 0.0405, -0.0004, -0.0061, 0.0053],
      ['5m', 'test', 0, 4740.0, 0.4962, 0.4801, 0.5123, 3102.0, 0.5011, 0.0049, -0.0181, 0.0279, 0.0003, -0.0021, 0.0027],
    ]],

  ['q3_momentum',
    ['horizon', 'period', 'prev', 'n', 'p_up', 'lo', 'hi', 'n_open', 'mean_p_open', 'resid_y_minus_p', 'resid_lo', 'resid_hi'],
    [
      ['15m', 'test', 0.0, 19043, 0.5276, 0.5174, 0.5383, 14387, 0.5252, 0.0052, -0.0074, 0.0175],
      ['15m', 'test', 1.0, 18946, 0.4698, 0.4597, 0.4794, 14343, 0.4775, -0.0112, -0.0237, 0.0003],
      ['15m', 'test', 'diff', 37989, -0.0578, -0.072, -0.0446, 28730, null, -0.0164, -0.03, -0.0013],
      ['15m', 'train', 'diff', 45229, -0.0562, -0.069, -0.0445, 38288, null, -0.0216, -0.0368, -0.0073],
      ['1h', 'test', 'diff', 9613, -0.0379, -0.063, -0.0146, 6945, null, -0.0016, -0.0359, 0.031],
      ['5m', 'test', 'diff', 95382, -0.0066, -0.0179, 0.0041, 61925, null, -0.0046, -0.018, 0.0076],
      ['5m', 'train', 'diff', 45678, -0.0178, -0.0284, -0.0072, 0, null, null, null, null],
    ]],

  ['q3_open_bias',
    ['horizon', 'asset', 'period', 'n', 'p_up', 'p_up_lo', 'p_up_hi', 'n_open', 'mean_p_open', 'bias', 'bias_lo', 'bias_hi', 'd_logloss_vs_half', 'dll_lo', 'dll_hi'],
    [
      ['15m', 'BTC', 'test', 7107.0, 0.5074, 0.498, 0.5173, 7092.0, 0.4991, -0.0088, -0.02, 0.0021, -0.0023, -0.0042, -0.0004],
      ['15m', 'ETH', 'test', 7107.0, 0.5008, 0.4917, 0.5098, 7079.0, 0.503, 0.0019, -0.009, 0.0122, -0.0035, -0.0057, -0.0013],
      ['5m', 'BTC', 'train', 11431.0, 0.5081, 0.5003, 0.5167, 0.0, null, null, null, null, null, null, null],
      ['15m', 'ALL', 'test', 37992.0, 0.4988, 0.4918, 0.5056, 28730.0, 0.5013, 0.003, -0.0063, 0.0126, -0.0026, -0.0039, -0.0012],
      ['5m', 'ALL', 'train', 45719.0, 0.5046, 0.4983, 0.5104, 0.0, null, null, null, null, null, null, null],
    ]],

  ['q4_concentration',
    ['period', 'horizon', 'n_wallets', 'matched_usd', 'top1', 'top10', 'top100', 'top1000', 'hhi'],
    [
      ['test', '15m', 170225, 797361182.51, 0.0227, 0.1467, 0.3954, 0.6981, 0.0034],
      ['test', '5m', 314475, 1685872738.52, 0.0312, 0.1062, 0.3182, 0.6168, 0.0025],
      ['train', '15m', 173472, 1106158654.75, 0.0274, 0.1389, 0.3889, 0.6329, 0.0032],
      ['test', 'ALL', 465905, 2835223797.38, 0.0267, 0.1046, 0.3082, 0.5931, 0.0021],
      ['train', 'ALL', 325346, 1832907953.87, 0.0171, 0.102, 0.3543, 0.6267, 0.0022],
    ]],

  ['q4_rank_buckets',
    ['vol_rank', 'n_wallets', 'usd_vol', 'vol_share', 'mean_maker_share', 'pnl', 'pnl_per_usd', 'share_profitable', 'pnl_train', 'pnl_test', 'fee_est', 'pnl_net', 'share_profitable_net'],
    [
      ['1-10', 10, 759368238.62, 0.0813, 0.6848, 9186172.63, 0.0123, 1.0, 3005583.34, 6180589.29, 1308324.7, 7877847.93, 1.0],
      ['11-100', 90, 1790356794.07, 0.1918, 0.6062, 18932935.63, 0.011, 0.9333, 8844114.01, 10088821.62, 4343417.76, 14589517.87, 0.9],
      ['101-1000', 900, 2630841242.5, 0.2818, 0.5572, 12661669.28, 0.0052, 0.7, 5554449.72, 7107219.56, 6524326.98, 6137342.3, 0.6011],
      ['1001-10000', 9000, 2280840015.85, 0.2443, 0.3685, -9411070.99, -0.0045, 0.3757, -5036134.26, -4374936.73, 8640106.73, -18051177.72, 0.3056],
      ['10001-max', 687485, 1874857211.46, 0.2008, 0.2341, -31502412.09, -0.0182, 0.3098, -12367920.08, -19134492.01, 8961815.02, -40464227.11, 0.2928],
    ]],

  ['q4_role_pnl',
    ['period', 'horizon', 'maker', 'usd', 'pnl', 'usd_resolved', 'pnl_per_usd'],
    [
      ['test', '15m', 'False', 824589944.95, 13475.71, 773952014.0, 0.0000174],
      ['test', '15m', 'True', 770132420.07, 136525.78, 722174074.22, 0.000189],
      ['test', '5m', 'False', 1692476819.54, -5192598.79, 1463050190.2, -0.00354],
      ['test', '5m', 'True', 1679112219.54, 5034689.3, 1455374795.93, 0.00346],
      ['train', '15m', 'False', 1150751588.85, -3021746.0, 1150751588.85, -0.00263],
      ['train', '15m', 'True', 1061552914.42, 3022198.24, 1061552914.42, 0.00284],
      ['train', '1d', 'False', 186868522.0, 152216.17, 186868522.0, 0.000815],
      ['train', '1d', 'True', 187739464.07, -152266.63, 187739464.07, -0.000811],
    ]],

  ['q4_top_wallets',
    WALLET_COLUMNS,
    [
      walletRow(WALLET_MAKER, 'top_volume', { volume: 152190794.27, markets: 58481, rank: 1, makerShare: 0.6458, pnl: 1028767.27, lo: 711473.13, hi: 1337405.25, fee: 44326.23, extreme: 0.9653, pickoff: 0.0022 }),
      walletRow(WALLET_RUNNER, 'top_volume', { volume: 90756485.36, markets: 33939, rank: 2, makerShare: 0.5961, pnl: 2400539.43, lo: 2020183.32, hi: 2771067.54, fee: 321497.91, extreme: 0.0247, pickoff: 0.1283 }),
      walletRow(WALLET_RUNNER, 'top_pnl', { volume: 90756485.36, markets: 33939, rank: 2, makerShare: 0.5961, pnl: 2400539.43, lo: 2020183.32, hi: 2771067.54, fee: 321497.91, extreme: 0.0247, pickoff: 0.1283 }),
      walletRow(WALLET_TAILER, 'bottom_pnl', { volume: 9059760.85, markets: 11009, rank: 114, makerShare: 0.3105, pnl: -401023.68, lo: -578570.54, hi: -247274.35, fee: 30259.38, extreme: 0.3761, pickoff: 0.0266 }),
      walletRow(WALLET_BURST, 'bottom_pnl', { volume: 3842824.5, markets: 34, rank: 299, makerShare: 0.4735, pnl: -290533.7, lo: -290533.7, hi: -290533.7, fee: 219.15, extreme: 0.9994, pickoff: null }),
    ]],

  ['q5_test',
    Q5_COLUMNS,
    [
      q5Row('15m', 'ALL', 2, 5, { trades: 10309.0, perDay: 7806.16, top1: 0.3178, net: 0.293, lo: 0.2036, hi: 0.3949 }),
      q5Row('15m', 'ALL', 4, 2, { trades: 6128.0, perDay: 6671.87, top1: 0.5114, net: 0.2835, lo: 0.1613, hi: 0.4273 }),
      q5Row('15m', 'ALL', 4, 5, { trades: 10554.0, perDay: 8323.0, top1: 0.6299, net: 0.1713, lo: 0.0794, hi: 0.2809 }),
      q5Row('15m', 'ALL', 6, 5, { trades: 12355.0, perDay: 8222.82, top1: 0.8608, net: 0.0433, lo: -0.02, hi: 0.115 }),
      q5Row('15m', 'ALL', 8, 5, { trades: 14094.0, perDay: 8189.33, top1: 0.4377, net: -0.0049, lo: -0.0522, hi: 0.0483 }),
      q5Row('5m', 'ALL', 2, 5, { trades: 33158.0, perDay: 25834.23, top1: 0.3741, net: 0.3458, lo: 0.2993, hi: 0.392 }),
      q5Row('5m', 'ALL', 4, 5, { trades: 36354.0, perDay: 28980.08, top1: 0.9991, net: 0.0641, lo: 0.0216, hi: 0.1108 }),
      q5Row('5m', 'ALL', 6, 5, { trades: 42387.0, perDay: 30071.11, top1: -3.479, net: -0.0313, lo: -0.0616, hi: -0.0016 }),
      q5Row('5m', 'ALL', 8, 5, { trades: 47557.0, perDay: 31515.99, top1: -4.131, net: -0.0331, lo: -0.0561, hi: -0.0098 }),
      q5Row('15m', 'asset=BTC', 4, 5, { trades: 2311.0, perDay: 5453.55, top1: 0.4985, net: 0.2354, lo: 0.1076, hi: 0.3804 }),
      q5Row('15m', 'asset=DOGE', 4, 5, { trades: 869.0, perDay: 142.15, top1: 0.1998, net: 0.559, lo: 0.4227, hi: 0.7178 }),
      q5Row('15m', 'asset=ETH', 4, 5, { trades: 2403.0, perDay: 1638.67, top1: -0.045, net: 0.0504, lo: -0.042, hi: 0.1664 }),
      q5Row('15m', 'asset=SOL', 4, 5, { trades: 2217.0, perDay: 687.08, top1: -3.366, net: -0.0272, lo: -0.1228, hi: 0.0644 }),
      q5Row('5m', 'asset=BTC', 4, 5, { trades: 8432.0, perDay: 26389.68, top1: 0.5884, net: 0.0888, lo: 0.033, hi: 0.1489 }),
      q5Row('5m', 'asset=SOL', 4, 5, { trades: 7835.0, perDay: 2159.23, top1: -0.571, net: -0.1111, lo: -0.1562, hi: -0.0586 }),
      q5Row('15m', 'month=2026-02', 4, 5, { trades: 2935.0, perDay: 10357.58, top1: 0.435, net: 0.1047, lo: -0.0386, hi: 0.2863 }),
      q5Row('15m', 'month=2026-04', 4, 5, { trades: 2810.0, perDay: 6594.94, top1: 0.5803, net: 0.2093, lo: 0.051, hi: 0.4078 }),
      q5Row('5m', 'month=2026-02', 4, 5, { trades: 5368.0, perDay: 20972.24, top1: 0.9538, net: 0.2223, lo: 0.0668, hi: 0.4404 }),
      q5Row('5m', 'month=2026-04', 4, 5, { trades: 11181.0, perDay: 32848.49, top1: 1.338, net: -0.0127, lo: -0.0683, hi: 0.0554 }),
    ]],

  ['validation_agreement',
    ['family', 'horizon', 'asset', 'rule', 'n', 'n_agree', 'n_resolved', 'rate', 'lo', 'hi', 'coverage'],
    [
      ['daily', '1d', 'BTC', 'noonET', 397, 397, 397, 1.0, 0.9904, 1.0, 1.0],
      ['daily', '1d', 'BTC', 'noonET_prevclose', 397, 389, 397, 0.9798, 0.9607, 0.9898, 1.0],
      ['hourly', '1h', 'BTC', '1m_candle', 5941, 5935, 5941, 0.999, 0.9978, 0.9995, 1.0],
      ['hourly', '1h', 'ETH', '1m_candle', 5624, 5620, 5624, 0.9993, 0.9982, 0.9997, 1.0],
      ['updown', '15m', 'BTC', '1s_last', 18028, 17751, 18028, 0.9846, 0.9827, 0.9863, 1.0],
      ['updown', '15m', 'BTC', '1s_lag-1', 18028, 17775, 18028, 0.986, 0.9841, 0.9876, 1.0],
      ['updown', '15m', 'BTC', '1s_lag+2', 18028, 17435, 18028, 0.9671, 0.9644, 0.9696, 1.0],
      ['updown', '15m', 'BTC', '1s_mean3', 18028, 17785, 18028, 0.9865, 0.9847, 0.9881, 1.0],
      ['updown_old', '15m', 'BTC', '1s_mean3', 2547, 2492, 2547, 0.9784, 0.972, 0.9834, 1.0],
      ['updown', '15m', 'ETH', '1s_last', 18024, 17790, 18024, 0.987, 0.9853, 0.9885, 1.0],
      ['updown', '15m', 'ETH', '1s_mean3', 18024, 17831, 18024, 0.9893, 0.9877, 0.9907, 1.0],
      ['updown', '15m', 'DOGE', '1s_mean3', 3188, 3132, 3188, 0.9824, 0.9773, 0.9864, 1.0],
    ]],

  ['validation_by_move',
    ['family', 'horizon', 'move_bp', 'size', 'sum', 'rate', 'lo', 'hi'],
    [
      ['hourly', '1h', '[0.0, 0.5)', 321, 320, 0.9969, 0.9826, 0.9994],
      ['hourly', '1h', '[50.0, inf)', 9634, 9632, 0.9998, 0.9992, 0.9999],
      ['updown', '15m', '[0.0, 0.5)', 1444, 902, 0.6247, 0.5994, 0.6493],
      ['updown', '15m', '[0.5, 1.0)', 1426, 1200, 0.8415, 0.8216, 0.8596],
      ['updown', '15m', '[2.0, 5.0)', 8993, 8965, 0.9969, 0.9956, 0.9978],
      ['updown', '15m', '[5.0, 10.0)', 13509, 13505, 0.9997, 0.9992, 0.9999],
      ['updown', '15m', '[50.0, inf)', 8355, 8355, 1.0, 0.9996, 1.0],
      ['updown_old', '15m', '[0.0, 0.5)', 137, 90, 0.6569, 0.5741, 0.7312],
    ]],

  ['validation_noise',
    ['family', 'horizon', 'asset', 'n_train', 'noise_bp', 'noise_bp_all'],
    [
      ['hourly', '1h', 'BTC', 5941, 0.05, 0.05],
      ['hourly', '1h', 'ETH', 5624, 0.05, 0.05],
      ['updown', '15m', 'BNB', 0, 0.8, 0.65],
      ['updown', '15m', 'BTC', 10921, 0.7, 0.75],
      ['updown', '15m', 'ETH', 10917, 0.8, 0.8],
      ['updown', '15m', 'XRP', 9197, 1.05, 1.05],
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
//   - q5Row, walletRow (below)
// -----------------------------------------------------------

function round(value) {
  return Math.round(value * 1e6) / 1e6;
}







// -----------------------------------------------------------
// q5Row
// -----------------------------------------------------------
//
// One q5_test row: the horizon, the slice, the fill delay D
// and the evidence window W, the trade count, the taker cost
// per day, the share of the PnL in the top 1 % of trades and
// the net return after the actual fee schedule with its CI.
// The other 30 columns follow from those the way the study
// relates them — the gross return is the net one plus the
// mean scheduled fee, each flat fee level a cent less per
// level, 75 test days.
//
// Used by:
//   - TABLES (above) — q5_test
// -----------------------------------------------------------

function q5Row(horizon, slice, D, W, { trades, perDay, top1, net, lo, hi }) {

  const fee = 0.0177;
  const days = slice.startsWith('month=') ? 28 : 75;
  const gross = round(net + fee);
  const [grossLo, grossHi] = [round(lo + fee), round(hi + fee)];
  const cost = round(perDay * days);
  // The net return at a flat fee of `level` cents per $ and its CI
  const flat = (level) => [round(gross - level * 0.01), round(grossLo - level * 0.01), round(grossHi - level * 0.01)];
  return [
    horizon, slice, D, W, trades, days, cost, perDay, 0.45, 0.48, round(gross * 2.5),
    gross, grossLo, grossHi, round(gross * cost), round(gross * 1.8), round(grossLo * 1.8), round(grossHi * 1.8), top1, round(gross * (1 - top1)),
    ...flat(0), ...flat(1), ...flat(2), ...flat(3),
    round(net + 0.004), round(lo + 0.004), round(hi + 0.004), fee, net, lo, hi,
  ];
}







// -----------------------------------------------------------
// walletRow
// -----------------------------------------------------------
//
// One q4_top_wallets row: the address, the list it is named
// in, its volume, rank and maker share, its gross PnL with
// the CI, the fee and the net PnL, and its price profile
// (the share traded at extreme prices, the pick-off share of
// its taker volume). The volume and PnL splits between the
// periods and the roles follow from those.
//
// Used by:
//   - TABLES (above) — q4_top_wallets
// -----------------------------------------------------------

function walletRow(address, list, { volume, markets, rank, makerShare, pnl, lo, hi, fee, extreme, pickoff }) {
  return [
    address, volume, round(volume * makerShare), markets, pnl, volume, 1764851613, 1775369131, round(volume * 0.3),
    round(pnl * 0.4), round(volume * 0.7), round(pnl * 0.6), round(pnl * makerShare), round(pnl * (1 - makerShare)),
    0.02, 0.48, 0.32, 0.18, extreme, pickoff, fee, round(pnl - fee), rank, makerShare, round(pnl / volume), list, lo, hi,
  ];
}
