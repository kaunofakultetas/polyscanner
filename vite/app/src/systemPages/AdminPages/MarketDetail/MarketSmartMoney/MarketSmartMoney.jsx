// -----------------------------------------------------------
//  [*] MarketDetail — MarketSmartMoney
//
//  "Smart money": where the skilled wallets stand in this
//  market (research/signals' skill tiers — top 1% + top 5%;
//  the crypto up/down domain has its own tiers):
//
//    GET /django/api/markets/<id>/smart-money
//
//  The answer carries condition_id, domain, tier_cuts, the
//  price (last1, last_at, stale_bucket), note,
//  stats_computed_at, ready and holders; the skilled tier's
//  n_long, n_short, net_position_tokens, net_flow_open,
//  net_flow_24h, net_flow_1h, taker_net_24h, imbalance_24h
//  and share_of_volume under skilled; the bottom tier's
//  n_long, n_short, net_position_tokens, net_flow_open and
//  net_flow_24h under bottom; whales_24h, new_wallets_24h,
//  taker_imbalance_24h and usd_all_24h; and top_holders,
//  each with address, skill, tier, n_resolved,
//  position_tokens, net_flow_open and last_trade.
//
//  Flows are USD, + = toward token1 (the market's first
//  outcome — its name is printed). The research verdict and
//  the price's staleness are ALWAYS shown: the study found
//  the flow informative almost only where the price is stale
//  (> 24 h) and no rule on it beat costs. `ready: false`
//  (every section null) is a pending state until the
//  aggregates hand over and the nightly wallet stats run.
//
//  Split into (root component last):
//
//    Fact             — one labelled number of the fact grid
//    FlowFacts        — the skilled / bottom / other-flow grid
//    holderColumns    — the top skilled holders' columns
//    MarketSmartMoney — the panel (default export)
//
//  Used by:
//    - MarketDetail
// -----------------------------------------------------------

import { useNavigate } from 'react-router-dom';
import { Alert } from '@mui/material';
import HourglassTopRoundedIcon from '@mui/icons-material/HourglassTopRounded';
import InfoOutlinedIcon from '@mui/icons-material/InfoOutlined';

import Panel from '@/components/Admin/Widget/Panel';
import DataTable from '@/components/DataTable/DataTable';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import HexId from '@/components/Other/HexId/HexId';
import PageLoading from '@/components/Other/PageLoading/PageLoading';
import QueryError from '@/components/Other/QueryError/QueryError';
import SignedValue from '@/components/Other/SignedValue/SignedValue';
import SkillTierChip from '@/components/Other/SkillTierChip/SkillTierChip';
import StaleChip from '@/components/Other/StaleChip/StaleChip';
import useFetchData from '@/hooks/useFetchData';
import { apiUrl } from '@/utils/api';
import { EMPTY, formatNumber, formatPercent, formatPrice, formatScore, formatTokens, formatUsd } from '@/utils/format';
import { formatDateTime, formatRelative } from '@/utils/timestamps';







// -----------------------------------------------------------
// Fact
// -----------------------------------------------------------
//
// A small label over a value (a node — SignedValue for
// flows), with an optional hint line.
//
// Used by:
//   - FlowFacts (below)
// -----------------------------------------------------------

function Fact({ label, value, hint }) {
  return (
    <div className="min-w-0">
      <div className="text-[12.5px] font-medium text-gray-500">{label}</div>
      <div className="mt-0.5 text-[16px] font-semibold text-gray-900 tabular-nums">{value ?? EMPTY}</div>
      {hint && <div className="mt-0.5 text-[12px] text-gray-500">{hint}</div>}
    </div>
  );
}







// -----------------------------------------------------------
// FlowFacts
// -----------------------------------------------------------
//
// Three groups of facts, set side by side between two
// hairlines with a rule between the groups (no boxes inside
// the panel): the skilled holders (the top 5% —
// tiers top1 + top: long / short, net position, flows since
// open / 24 h / 1 h, their own taker flow, imbalance, share
// of volume), the bottom tier, and the other informed-flow
// proxies (whales, new wallets, taker imbalance, 24 h
// volume).
//
// Used by:
//   - MarketSmartMoney (below)
// -----------------------------------------------------------

function FlowFacts({ doc, firstOutcome }) {

  const skilled = doc.skilled ?? {};
  const bottom = doc.bottom ?? {};
  const counts = (group) => `${formatNumber(group.n_long)} / ${formatNumber(group.n_short)}`;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-y-6 lg:divide-x lg:divide-gray-200 border-y border-gray-200 py-5">
      <div className="lg:pr-6">
        <div className="mb-3 text-[14px] font-semibold text-gray-900">Skilled (top 5%)</div>
        <div className="grid grid-cols-2 gap-x-4 gap-y-4">
          <Fact label="Long / short" value={counts(skilled)} hint={`"${firstOutcome}" / the opposite`} />
          <Fact label="Net position" value={formatTokens(skilled.net_position_tokens, { signed: true })} hint={`tokens; + = "${firstOutcome}"`} />
          <Fact label="Flow since open" value={<SignedValue value={skilled.net_flow_open} />} />
          <Fact label="Flow 24 h" value={<SignedValue value={skilled.net_flow_24h} />} />
          <Fact label="Flow 1 h" value={<SignedValue value={skilled.net_flow_1h} />} />
          <Fact label="Their taker flow 24 h" value={<SignedValue value={skilled.taker_net_24h} />} />
          <Fact label="Imbalance 24 h" value={formatPercent(skilled.imbalance_24h, { digits: 1, signed: true })} hint="flow / 24 h volume" />
          <Fact label="Share of volume" value={formatPercent(skilled.share_of_volume)} hint="since the market opened" />
        </div>
      </div>

      <div className="lg:px-6">
        <div className="mb-3 text-[14px] font-semibold text-gray-900">Bottom 5%</div>
        <div className="grid grid-cols-2 gap-x-4 gap-y-4">
          <Fact label="Long / short" value={counts(bottom)} hint={`"${firstOutcome}" / the opposite`} />
          <Fact label="Net position" value={formatTokens(bottom.net_position_tokens, { signed: true })} hint={`tokens; + = "${firstOutcome}"`} />
          <Fact label="Flow since open" value={<SignedValue value={bottom.net_flow_open} />} />
          <Fact label="Flow 24 h" value={<SignedValue value={bottom.net_flow_24h} />} />
        </div>
      </div>

      <div className="lg:pl-6">
        <div className="mb-3 text-[14px] font-semibold text-gray-900">Other flows, 24 h</div>
        <div className="grid grid-cols-2 gap-x-4 gap-y-4">
          <Fact label="Whales (≥ $5k)" value={<SignedValue value={doc.whales_24h} />} hint="taker trades" />
          <Fact label="New wallets" value={<SignedValue value={doc.new_wallets_24h} />} hint="younger than 7 d" />
          <Fact label="Taker imbalance" value={formatPercent(doc.taker_imbalance_24h, { digits: 1, signed: true })} />
          <Fact label="Volume" value={formatUsd(doc.usd_all_24h)} hint={doc.holders !== null && doc.holders !== undefined ? `${formatNumber(doc.holders)} ${doc.holders === 1 ? 'wallet' : 'wallets'} in the market` : undefined} />
        </div>
      </div>
    </div>
  );
}







// -----------------------------------------------------------
// holderColumns
// -----------------------------------------------------------
//
// The top skilled holders: wallet, tier chip, skill score,
// resolved-market record, position (signed: + = the first
// outcome), their net flow since open and last trade.
//
// Used by:
//   - MarketSmartMoney (below)
// -----------------------------------------------------------

function holderColumns(domain) {
  return [
    { key: 'address', label: 'Wallet', render: (row) => <HexId value={row.address} to={`/wallets/${row.address}`} /> },
    { key: 'tier', label: 'Tier', render: (row) => <SkillTierChip tier={row.tier} domain={domain} empty /> },
    { key: 'skill', label: 'Skill score (t)', align: 'right', render: (row) => formatScore(row.skill) },
    { key: 'n_resolved', label: 'Resolved markets', align: 'right', render: (row) => formatNumber(row.n_resolved) },
    { key: 'position_tokens', label: 'Position', align: 'right', headerTitle: 'Positive — the first outcome; negative — the opposite one', render: (row) => formatTokens(row.position_tokens, { signed: true }) },
    { key: 'net_flow_open', label: 'Flow since open', align: 'right', render: (row) => <SignedValue value={row.net_flow_open} /> },
    { key: 'last_trade', label: 'Last trade', render: (row) => <span title={formatDateTime(row.last_trade, { seconds: true })} className="text-gray-600">{formatRelative(row.last_trade)}</span> },
  ];
}







// -----------------------------------------------------------
// MarketSmartMoney (default export)
// -----------------------------------------------------------
//
// `market` is the /markets/<id> document (its outcome names
// label the sides); a holder row opens the wallet page.
//
// Used by:
//   - MarketDetail
// -----------------------------------------------------------

export default function MarketSmartMoney({ market }) {

  const navigate = useNavigate();
  const { data, loadingData, error, refetch } = useFetchData(apiUrl(`/markets/${market.condition_id}/smart-money`), null, true);
  const firstOutcome = market.outcomes?.[0] ?? 'Outcome 1';
  const price = data?.price;


  return (
    <Panel
      title="Smart money"
      subtitle={data?.domain === 'ud' ? 'Skilled wallets\' positions and flows · crypto Up/Down skill tiers' : 'Skilled wallets\' positions and flows in this market'}
      actions={data?.stats_computed_at ? <span className="text-xs text-gray-500">Skill scores computed {formatDateTime(data.stats_computed_at)}</span> : null}
    >
      {loadingData && !data && <PageLoading label="Loading the smart-money data…" minHeight={160} />}
      {error && !data && <QueryError error={error} onRetry={refetch} />}

      {data && (
        <div className="flex flex-col gap-4">
          <Alert severity="info" icon={<InfoOutlinedIcon />} sx={{ borderRadius: '12px' }}>
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <b>Analytics, not a trading signal.</b>
              <span className="inline-flex items-center gap-1.5 text-[13px]">
                Price {formatPrice(price?.last1)}{price?.last_at ? ` · ${formatRelative(price.last_at)}` : ''}
                <StaleChip bucket={price?.stale_bucket} />
              </span>
            </div>
            <span className="block mt-1 text-[13px]">
              In the study, skilled flow carries information almost only when the price is stale (&gt; 24 h); in an active
              market the price already has it, and no rule built on it beat costs out of sample. Flows are in USD; positive
              means toward "{firstOutcome}".
            </span>
            {data.note && <span className="block mt-1 text-xs text-gray-600">Study note: {data.note}</span>}
          </Alert>

          {data.ready === false ? (
            <EmptyState tone="pending" icon={HourglassTopRoundedIcon} title="The smart-money data is still being prepared">
              Positions and flows appear once the analytics aggregates are ready and the nightly wallet stats
              have computed the skill scores.
            </EmptyState>
          ) : (
            <>
              <FlowFacts doc={data} firstOutcome={firstOutcome} />
              <div>
                <h3 className="m-0 mb-1.5 text-[13px] font-semibold text-gray-700">Top skilled holders</h3>
                <DataTable
                  columns={holderColumns(data.domain)}
                  rows={data.top_holders ?? []}
                  rowKey={(row) => row.address}
                  onRowClick={(row) => navigate(`/wallets/${row.address}`)}
                  dense
                  caption="Top skilled holders"
                  empty={<EmptyState compact title="No skilled holders">No skilled wallet holds a position in this market.</EmptyState>}
                />
              </div>
            </>
          )}
        </div>
      )}
    </Panel>
  );
}
