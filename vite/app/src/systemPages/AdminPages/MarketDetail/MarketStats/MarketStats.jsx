// -----------------------------------------------------------
//  [*] MarketDetail — MarketStats
//
//  The market's trading stats as six tiles: maker volume,
//  maker fills, all fill rows, the last price (with the
//  implied probability of outcome 0), and the first and last
//  trade. Volume counts maker rows only — one match is k
//  maker rows + 1 taker aggregate row.
//
//  `stats` is null until the analytics aggregates have seen
//  the market (ready: false during the bootstrap) — then an
//  explanatory placeholder takes the tiles' place.
//
//  Used by:
//    - MarketDetail
// -----------------------------------------------------------

import HourglassTopRoundedIcon from '@mui/icons-material/HourglassTopRounded';

import Panel from '@/components/Admin/Widget/Panel';
import StatTile from '@/components/Admin/Widget/StatTile';
import OddsBar from '@/components/Other/OddsBar/OddsBar';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import { formatNumber, formatPercent, formatPrice, formatUsd } from '@/utils/format';
import { formatDateTime, formatRelative } from '@/utils/timestamps';







// -----------------------------------------------------------
// MarketStats (default export)
// -----------------------------------------------------------
//
// A 2- (phones) / 3-column tile grid; `market` is the
// /markets/<id> document.
//
// Used by:
//   - MarketDetail
// -----------------------------------------------------------

export default function MarketStats({ market, className = '' }) {

  const stats = market.stats;
  const firstOutcome = market.outcomes?.[0] ?? 'Outcome 1';

  if (!stats) {
    return (
      <Panel className={className}>
        <div className="h-full flex items-center justify-center">
          <EmptyState tone="pending" icon={HourglassTopRoundedIcon} title="The market statistics are still being computed">
            The volume, the number of trades and the last price appear once the analytics aggregates
            are ready. The candles and the latest fills below work already.
          </EmptyState>
        </div>
      </Panel>
    );
  }


  return (
    <div className={`grid grid-cols-1 min-[480px]:grid-cols-2 xl:grid-cols-3 gap-x-6 gap-y-5 content-start ${className}`}>
      <StatTile
        label="Volume"
        value={formatUsd(stats.volume_usd)}
        title={formatUsd(stats.volume_usd, { compact: false })}
        sub="Sum of the maker trades, USD"
      />
      <StatTile
        label="Trades"
        value={formatNumber(stats.n_fills, { compact: true })}
        title={formatNumber(stats.n_fills)}
        sub="Number of maker trades"
      />
      <StatTile
        label="All rows"
        value={formatNumber(stats.n_rows, { compact: true })}
        title={formatNumber(stats.n_rows)}
        sub="Maker + taker records"
      />
      <StatTile
        label="Last price"
        value={formatPrice(stats.last_price1)}
        visual={<OddsBar value={stats.last_price1} width="100%" />}
        sub={`Probability of "${firstOutcome}": ${formatPercent(stats.last_price1)}`}
      />
      <StatTile
        label="First trade"
        value={formatDateTime(stats.first_trade_at).slice(0, 10)}
        sub={formatDateTime(stats.first_trade_at)}
      />
      <StatTile
        label="Last trade"
        value={formatRelative(stats.last_trade_at)}
        sub={formatDateTime(stats.last_trade_at)}
      />
    </div>
  );
}
