// -----------------------------------------------------------
//  [*] Test support — the skill study's result tables
//
//  The tables of the skill study behind the smart-money
//  page — the tiers by funding, luck against skill, the
//  minimum sample, the persistence of the top wallets: each
//  as its name, the columns of its CSV in
//  research/skill/results/ and a handful of rows in their
//  range. edges.js turns them into the API's answers.
//
//  The rows are real rows of the study's CSVs (rounded to six
//  decimals, empty cells as null), for both universes the
//  page switches between — outside crypto up/down (rest) and
//  inside it (updown). The luck tables keep the bootstrap
//  null the page reads plus one entry-price row it must skip;
//  the sample-size table keeps windows with and without an
//  IC and one row of another score; the top-N table one row
//  of another score. The top wallets are the fixture world's
//  sharp trader and market maker and one more invented
//  address, with a real wallet's numbers — no real wallet
//  appears anywhere. Tables are listed by name, the order the
//  API lists them in.
//
//  Used by:
//    - edges.js — RESULT_TABLES, the study's table list
//    - the smart-money page tests — the values they assert on
// -----------------------------------------------------------

import { WALLET_MAKER, WALLET_SHARP } from '../fixtures';


// A third top wallet the fixture world does not otherwise
// know — invented, like every address here
const WALLET_TOP_MIXED = `0x${'9e'.repeat(20)}`;

// The columns every tier table shares
const TIER_COLUMNS = ['universe', 'dim', 'tier', 'wallets', 'share_profitable', 'usd_bn', 'pnl_m', 'pnl_lo_m', 'pnl_hi_m', 'roi', 'roi_lo', 'roi_hi', 'maker_share', 'median_pnl'];

// The columns of both luck tables
const LUCK_COLUMNS = ['universe', 'null', 'stratum', 'wallets', 'pi0', 'real_share_t_gt2', 'null_share_t_gt2', 'real_share_t_lt_m2', 'null_share_t_lt_m2', 'sd_t_real', 'sd_t_null', 'mean_t_real', 'mean_t_null', 'median_t', 'share_p1_lt_01', 'pi_plus_0.05', 'pi_minus_0.05', 'fdr_plus_0.05', 'pi_plus_0.1', 'pi_minus_0.1', 'fdr_plus_0.1', 'pi_plus_0.2', 'pi_minus_0.2', 'fdr_plus_0.2', 'pi_plus_0.4', 'pi_minus_0.4', 'fdr_plus_0.4'];

// The columns of both sample-size tables
const MINSAMPLE_COLUMNS = ['universe', 'window', 'k', 'score', 'prior_units', 'n_ic', 'ic_roi', 'ic_edge'];

// The columns of both top-N tables
const TOPN_COLUMNS = ['score', 'top_n', 'period', 'usd', 'pnl', 'pnl_lo', 'pnl_hi', 'roi', 'roi_lo', 'roi_hi', 'edge', 'edge_lo', 'edge_hi', 'carried_pnl', 'carried_roi', 'maker_share', 'maker_roi', 'taker_roi'];

// The columns of both top-wallet tables
const WALLET_COLUMNS = ['rank', 'address', 'score', 'edge_raw', 'n_markets', 'n_units', 'volume_usd', 'pnl_usd', 'roi', 'category_focus', 'category_focus_share', 'maker_share', 'two_sided', 'hold', 'style', 'first_trade', 'last_trade'];


// The study's tables, each its name, columns and rows
export const TABLES = [

  // Profits, losses and volume of both universes
  ['q1_concentration',
    ['universe', 'what', 'n', 'total_m', 'gini', 'top0.1pct', 'top1pct', 'top10pct', 'top10', 'top100', 'top1000'],
    [
      ['rest', 'profits', 743115, 939.596589, 0.974829, 0.559087, 0.810616, 0.969557, 0.107082, 0.308941, 0.595617],
      ['rest', 'losses', 1562987, 940.765634, 0.961536, 0.486748, 0.740216, 0.950155, 0.058669, 0.211724, 0.441031],
      ['rest', 'volume', 2339756, 45677.106426, 0.958336, 0.589386, 0.80713, 0.933538, 0.050565, 0.197358, 0.481074],
      ['updown', 'profits', 228946, 172.969942, 0.945497, 0.273285, 0.565172, 0.938048, 0.06388, 0.198761, 0.444893],
    ]],

  // Both universes' wallet results
  ['q1_summary',
    ['universe', 'wallets', 'usd_bn', 'pnl_sum_m', 'share_profitable', 'share_pnl_zero', 'share_profitable_vol1k', 'wallets_vol1k', 'share_pnl_gt_1k', 'share_pnl_lt_minus_1k', 'gross_profit_m', 'gross_loss_m', 'pnl_q01', 'pnl_q10', 'pnl_q25', 'pnl_median', 'pnl_q75', 'pnl_q90', 'pnl_q99', 'roi_median', 'roi_median_vol1k', 'roi_buy_median', 'pooled_roi', 'pooled_roi_lo', 'pooled_roi_hi', 'share_no_buy', 'median_markets', 'maker_share'],
    [
      ['rest', 2339756, 45.677106, -1.169045, 0.317604, 0.023867, 0.337486, 929114, 0.022152, 0.035303, 939.596589, -940.765634, -4072.2335, -166.68, -21.55, -1.36, 0.56, 42.14, 2746.7225, -0.001042, -0.000536, -0.002024, -0.000026, -0.000081, 0.00003, 0.000797, 8, 0.472904],
      ['updown', 683707, 8.813153, -0.127492, 0.33486, 0.008429, 0.309635, 183920, 0.028286, 0.06027, 172.969942, -173.097434, -4187, -349.082, -50.395, -5.35, 2.34, 57.124, 4567.47, -0.053028, -0.021628, -0.074, -0.000014, -0.000077, 0.000059, 0.002362, 6, 0.492733],
    ]],

  // PnL by maker share outside crypto up/down — every tier
  ['q1_tiers_maker_rest', TIER_COLUMNS, [
    ['rest', 'maker_frac', '<5%', 1526548, 0.264928, 7.352182, -128.596034, -177.145293, -84.996177, -0.017491, -0.023022, -0.01189, 0.00931, -2.26],
    ['rest', 'maker_frac', '5-25%', 176191, 0.345131, 5.455515, -47.10362, -76.14846, -21.294654, -0.008634, -0.013407, -0.004047, 0.141145, -6.83],
    ['rest', 'maker_frac', '25-50%', 322346, 0.396028, 9.262292, 32.490329, -25.656552, 111.271611, 0.003508, -0.002999, 0.010873, 0.397661, -0.24],
    ['rest', 'maker_frac', '50-75%', 206613, 0.477119, 13.915539, 118.253837, 82.359623, 155.835838, 0.008498, 0.005783, 0.011329, 0.623669, 0],
    ['rest', 'maker_frac', '75-95%', 51993, 0.493951, 7.777083, 23.236063, -13.801474, 58.921239, 0.002988, -0.001519, 0.007997, 0.839023, 0],
    ['rest', 'maker_frac', '>95%', 56065, 0.463052, 1.914495, 0.55038, -4.665089, 4.301738, 0.000287, -0.001976, 0.002547, 0.979537, 0],
  ]],

  // PnL by maker share inside crypto up/down — three tiers
  ['q1_tiers_maker_updown', TIER_COLUMNS, [
    ['updown', 'maker_frac', '<5%', 398464, 0.313717, 1.410306, -20.872549, -23.47267, -18.00651, -0.0148, -0.016519, -0.012714, 0.007812, -4.06],
    ['updown', 'maker_frac', '50-75%', 59552, 0.381599, 2.3908, 14.408093, 12.307093, 16.694061, 0.006026, 0.005151, 0.006973, 0.625743, -7.5],
    ['updown', 'maker_frac', '>95%', 67675, 0.416934, 0.671084, -3.728227, -6.774483, -1.240093, -0.005556, -0.010068, -0.001841, 0.983849, -3.6],
  ]],

  // PnL by turnover outside crypto up/down — every tier
  ['q1_tiers_volume_rest', TIER_COLUMNS, [
    ['rest', 'usd', '<$100', 657279, 0.296173, 0.02111, -4.61142, -5.229827, -4.116671, -0.218444, -0.245129, -0.19496, 0.116595, -1],
    ['rest', 'usd', '$100-1k', 753363, 0.311781, 0.326516, -22.780379, -27.16415, -19.413571, -0.069768, -0.087331, -0.057467, 0.148576, -0.73],
    ['rest', 'usd', '$1k-10k', 652966, 0.32829, 2.247355, -60.854287, -79.294245, -49.828688, -0.027078, -0.032473, -0.022884, 0.227759, -1.82],
    ['rest', 'usd', '$10k-100k', 247195, 0.345488, 5.605147, -71.50805, -102.594458, -49.288586, -0.012758, -0.016361, -0.009858, 0.260987, -6.93],
    ['rest', 'usd', '$100k-1M', 23612, 0.45371, 6.425125, -68.433992, -112.692248, -33.134277, -0.010651, -0.015841, -0.005628, 0.385713, -55.07],
    ['rest', 'usd', '$1M-10M', 4714, 0.5577, 12.058774, 44.018374, 8.8352, 82.662439, 0.00365, 0.000732, 0.006823, 0.508046, 276.635],
    ['rest', 'usd', '>$10M', 627, 0.727273, 18.993079, 183.000709, 108.625487, 292.588659, 0.009635, 0.006117, 0.014038, 0.577607, 110111.54],
  ]],

  // PnL by turnover inside crypto up/down — three tiers
  ['q1_tiers_volume_updown', TIER_COLUMNS, [
    ['updown', 'usd', '<$100', 316802, 0.355613, 0.008679, -1.27806, -1.32699, -1.232628, -0.147259, -0.151398, -0.143025, 0.226776, -1.74],
    ['updown', 'usd', '$10k-100k', 47410, 0.340287, 1.384613, 1.861618, -1.608095, 4.820558, 0.001345, -0.001178, 0.00348, 0.349773, -254.47],
    ['updown', 'usd', '>$10M', 94, 0.946809, 2.405003, 27.587349, 25.685418, 29.226936, 0.011471, 0.010706, 0.012082, 0.613565, 203050.025],
  ]],

  // Four sample-size strata and the pooled row under the
  // bootstrap null, and the pooled row under the entry-price
  // null (outside crypto up/down)
  ['q2_luck_rest', LUCK_COLUMNS, [
    ['rest', 'B_bootstrap', '10-19', 387974, 0.639445, 0.059942, 0.021214, 0.148378, 0.022477, 2.037912, 1.0044, -0.576006, 0.00034, -0.660421, 0.035229, 0.04834, 0.139063, 0.248515, 0.058209, 0.178276, 0.354533, 0.066647, 0.235779, 0.489654, 0.056861, 0.291057, 0.692229],
    ['rest', 'B_bootstrap', '20-49', 336165, 0.624193, 0.093151, 0.021857, 0.167126, 0.022046, 2.384553, 1.002094, -0.493437, -0.000402, -0.601189, 0.063579, 0.080607, 0.156813, 0.162193, 0.087934, 0.192618, 0.261949, 0.091249, 0.241003, 0.406195, 0.078618, 0.290969, 0.613589],
    ['rest', 'B_bootstrap', '100-299', 41790, 0.496243, 0.034314, 0.023305, 0.372386, 0.021693, 2.780414, 1.00257, -1.608827, -0.001662, -1.330093, 0.030079, 0.022602, 0.366249, 0.354375, 0.017519, 0.411058, 0.58615, 0.00783, 0.461072, 0.863723, -0.01095, 0.509462, 1],
    ['rest', 'B_bootstrap', '1000+', 2841, 0.413939, 0.074974, 0.024067, 0.42485, 0.021294, 4.442975, 1.00155, -2.485418, 0.001365, -1.38855, 0.05667, 0.068497, 0.416262, 0.13125, 0.082084, 0.44428, 0.20137, 0.095882, 0.471454, 0.301538, 0.103062, 0.490954, 0.445455],
    ['rest', 'B_bootstrap', 'all', 879219, 0.621201, 0.071637, 0.021749, 0.180424, 0.022156, 2.340517, 1.003019, -0.649043, -0.000098, -0.691865, 0.047989, 0.059429, 0.170835, 0.207182, 0.066196, 0.208932, 0.319365, 0.070146, 0.260769, 0.46966, 0.058192, 0.312008, 0.681021],
    ['rest', 'A_entry_price', 'all', 879219, 0.986275, 0.071637, 0.07353, 0.180424, 0.10217, 2.340517, 2.075486, -0.649043, -0.238684, -0.691865, 0.060927, 0.01542, 0.084309, 0.615246, -0.000947, 0.107623, 1, -0.034451, 0.135067, 1, -0.096017, 0.140682, 1],
  ]],

  // Two strata and the pooled row under the bootstrap null
  // (inside crypto up/down)
  ['q2_luck_updown', LUCK_COLUMNS, [
    ['updown', 'B_bootstrap', '10-19', 77760, 0.605195, 0.025926, 0.023589, 0.246978, 0.022006, 1.838445, 1.009089, -1.046008, 0.001255, -0.982678, 0.020409, 0.011709, 0.234356, 0.563728, 0.005581, 0.292605, 0.844277, -0.003922, 0.357626, 1, -0.027675, 0.41767, 1],
    ['updown', 'B_bootstrap', '1000+', 13498, 0.384798, 0.144614, 0.023442, 0.380204, 0.021722, 4.415193, 1.002409, -1.561832, -0.002926, -1.060209, 0.123278, 0.136624, 0.373622, 0.06578, 0.146488, 0.403934, 0.116093, 0.153475, 0.43196, 0.200463, 0.154778, 0.454453, 0.332097],
    ['updown', 'B_bootstrap', 'all', 267995, 0.519607, 0.02678, 0.023163, 0.335491, 0.02224, 2.288268, 1.005033, -1.47659, 0.000149, -1.249288, 0.021124, 0.014633, 0.326382, 0.470255, 0.010535, 0.381184, 0.711486, 0.001253, 0.439787, 0.976453, -0.01861, 0.494179, 1],
  ]],

  // The recommended score's IC by prior sample over a few
  // windows — some without enough wallets for an IC — and one
  // row of another score (outside crypto up/down)
  ['q3_minsample_rest', MINSAMPLE_COLUMNS, [
    ['rest', '2023Q3', 2, 'tstat_roi_g', '1-2', 46, 0.010176, 0.092199],
    ['rest', '2023Q3', 2, 'tstat_roi_g', '3-4', 25, null, null],
    ['rest', '2023Q3', 2, 'tstat_roi_g', '5-9', 40, 0.203565, 0.141088],
    ['rest', '2023Q3', 2, 'tstat_roi_g', '300+', 0, null, null],
    ['rest', '2023Q4', 3, 'tstat_roi_g', '1-2', 41, -0.343206, -0.074042],
    ['rest', '2023Q4', 3, 'tstat_roi_g', '3-4', 26, null, null],
    ['rest', '2023Q4', 3, 'tstat_roi_g', '5-9', 43, -0.088194, -0.035186],
    ['rest', '2024Q1', 4, 'tstat_roi_g', '3-4', 39, 0.123684, 0.058704],
    ['rest', '2024Q1', 4, 'tstat_roi_g', '10-19', 60, 0.054348, 0.074354],
    ['rest', '2025Q1', 8, 'tstat_roi_g', '100-299', 779, 0.168393, 0.140117],
    ['rest', '2025Q1', 8, 'tstat_roi_g', '300+', 208, 0.453121, 0.330816],
    ['rest', '2025Q1', 8, 'roi', '300+', 324, 0.271378, 0.168998],
    ['rest', '2025Q2', 9, 'tstat_roi_g', '100-299', 1171, 0.178362, 0.134514],
    ['rest', '2025Q2', 9, 'tstat_roi_g', '300+', 374, 0.286901, 0.235003],
  ]],

  // The same inside crypto up/down — two buckets, two windows
  ['q3_minsample_updown', MINSAMPLE_COLUMNS, [
    ['updown', '2025Q4', 11, 'tstat_roi_g', '1-2', 542, -0.018833, -0.010463],
    ['updown', '2025Q4', 11, 'tstat_roi_g', '300+', 190, 0.351909, 0.306682],
    ['updown', '2026Q1', 12, 'tstat_roi_g', '1-2', 3430, -0.179668, -0.242104],
    ['updown', '2026Q1', 12, 'tstat_roi_g', '300+', 1461, 0.22416, 0.193047],
  ]],

  // The top 100 / 1,000 by the recommended score in both
  // periods, and one row of the plain ROI ranking (outside
  // crypto up/down)
  ['q3_topn_rest', TOPN_COLUMNS, [
    ['tstat_roi_g', 100, 'holdout', 61013683.04, 1258334.2, 811283.017, 1787163.5995, 0.020624, 0.013571, 0.029043, 0.013621, 0.007764, 0.019903, -425765.615114, -0.043319, 0.833723, 0.01591, 0.044258],
    ['tstat_roi_g', 100, 'select', 389484930.27, 7349447.62, 4377554.26975, 11249592.859, 0.01887, 0.011314, 0.028186, 0.007725, 0.00329, 0.012103, 2407568.177284, 0.014256, 0.691582, 0.011602, 0.035166],
    ['roi', 1000, 'holdout', 1349212.53, 82202.65, -30635.89575, 233475.40625, 0.060926, -0.024126, 0.146056, -0.00426, -0.023086, 0.010723, -25289.153305, -0.020412, 0.531223, 0.013376, 0.114811],
    ['tstat_roi_g', 1000, 'holdout', 439707501.99, 11280272.98, 9423545.5245, 13353391.102, 0.025654, 0.021638, 0.029322, 0.011971, 0.009725, 0.014196, 454900.883075, 0.004282, 0.692651, 0.022286, 0.033243],
    ['tstat_roi_g', 1000, 'select', 1549088090.09, 29271993.21, 22889700.15675, 38580636.4685, 0.018896, 0.013134, 0.024158, 0.008541, 0.006118, 0.011746, 12071722.780276, 0.01462, 0.650271, 0.015765, 0.024719],
  ]],

  // The same inside crypto up/down
  ['q3_topn_updown', TOPN_COLUMNS, [
    ['tstat_roi_g', 100, 'holdout', 400037257.12, 6000301.62, 5482082.8695, 6502571.073, 0.014999, 0.01385, 0.016146, 0.007308, 0.006078, 0.008457, 688712.082648, 0.011459, 0.636883, 0.01104, 0.021945],
    ['tstat_roi_g', 100, 'select', 146779198.51, 2300027.9, 2004479.6615, 2609156.47975, 0.01567, 0.013782, 0.017729, 0.00809, 0.006779, 0.009444, 557460.833729, 0.019287, 0.317487, 0.015764, 0.015626],
    ['tstat_roi_g', 1000, 'holdout', 816140402.38, 11408397.82, 10586749.733, 12250956.1255, 0.013978, 0.013197, 0.014805, 0.007078, 0.006071, 0.008052, 3278289.538718, 0.012706, 0.622891, 0.010407, 0.019878],
    ['tstat_roi_g', 1000, 'select', 280416134.29, 2903365.62, 2269007.811, 3595946.4945, 0.010354, 0.008059, 0.012629, 0.00533, 0.003794, 0.0069, -200615.879548, -0.002165, 0.378047, 0.00788, 0.011857],
  ]],

  // The current top wallets by the score outside crypto
  // up/down — a market maker, a mixed and a directional one
  ['top_wallets_rest', WALLET_COLUMNS, [
    [1, WALLET_MAKER, 115.718181, 0.140209, 23, 23, 17615.960938, 3884.100098, 0.220488, 'politics', 0.997719, 0.995065, 0.77706, 0.002223, 'mm', '2024-10-29 09:12:36+00:00', '2026-03-26 05:05:09+00:00'],
    [2, WALLET_TOP_MIXED, 85.874078, 0.153548, 17, 17, 11147.709961, 3053.050049, 0.273872, 'politics', 0.9914, 0, 0.724059, 0.001623, 'mixed', '2024-11-04 05:11:51+00:00', '2026-01-21 22:19:12+00:00'],
    [3, WALLET_SHARP, 11.860748, 0.133823, 12165, 2956, 3843.810059, 1102.130005, 0.286729, 'sports', 0.997903, 0.979453, 0.191118, 0.690044, 'directional', '2025-12-30 15:45:21+00:00', '2026-02-17 13:26:33+00:00'],
  ]],

  // The top wallet inside crypto up/down
  ['top_wallets_updown', WALLET_COLUMNS, [
    [1, WALLET_MAKER, 105.952893, 0.0088, 28617, 11913, 72589576, 874924.125, 0.012053, 'crypto_updown', 1, 0.808961, 0.715515, 0.006989, 'mm', '2025-10-29 09:02:59+00:00', '2026-02-20 09:06:14+00:00'],
  ]],
];
