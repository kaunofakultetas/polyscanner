// -----------------------------------------------------------
//  [*] MarketDetail — MarketHolders
//
//  The top 20 holders on each side of the market, side by
//  side (stacked on narrow screens):
//    - long  — net long outcome 0 ("Yes"): position1 > 0
//    - short — net long outcome 1 ("No"):  position1 < 0
//  with the position size in tokens, the average entry price
//  IN THE HOLDER'S OWN TOKEN (the API's VWAPs are token1-
//  equivalent; a "No" holder paid 1 − vwap_short1 per "No"),
//  and the PnL — realized once the market resolved, marked at
//  the last maker price while it is open; net of the on-chain
//  fees (V2 era — the pre-2026-04-28 tape has none).
//
//  Holders are listed only once the analytics aggregates are
//  ready (holders.ready); before that the panel explains it.
//
//  Split into (root component last):
//
//    PNL_KIND_LABELS — realized / marked as short tags
//    holderColumns   — the table columns for one side
//    MarketHolders   — the panel (default export)
//
//  Used by:
//    - MarketDetail
// -----------------------------------------------------------

import { useNavigate } from 'react-router-dom';
import HourglassTopRoundedIcon from '@mui/icons-material/HourglassTopRounded';

import Panel from '@/components/Admin/Widget/Panel';
import DataTable from '@/components/DataTable/DataTable';
import EmptyState from '@/components/Other/EmptyState/EmptyState';
import HexId from '@/components/Other/HexId/HexId';
import SignedValue from '@/components/Other/SignedValue/SignedValue';
import { formatPrice, formatTokens } from '@/utils/format';


// realized = resolved market (cash + payout · position);
// marked = open market, valued at the last maker price
const PNL_KIND_LABELS = {
  realized: 'realized',
  marked: 'marked',
};







// -----------------------------------------------------------
// holderColumns
// -----------------------------------------------------------
//
// Columns for the long or the short side: rank, wallet,
// position (absolute tokens), entry price in the side's own
// token, PnL with its kind.
//
// Used by:
//   - MarketHolders (below)
// -----------------------------------------------------------

function holderColumns(side) {
  return [
    { key: 'rank', label: '#', render: (row, index) => <span className="text-gray-400">{index + 1}</span> },
    { key: 'address', label: 'Wallet', render: (row) => <HexId value={row.address} to={`/wallets/${row.address}`} /> },
    { key: 'position1', label: 'Position', align: 'right', render: (row) => formatTokens(Math.abs(row.position1)) },
    {
      key: 'vwap',
      label: 'Entry price',
      align: 'right',
      headerTitle: 'Average purchase price, in this side\'s own token',
      render: (row) => {
        const vwap = side === 'long' ? row.vwap_long1 : row.vwap_short1;
        return formatPrice(side === 'long' || vwap === null || vwap === undefined ? vwap : 1 - vwap);
      },
    },
    {
      key: 'pnl',
      label: 'PnL',
      align: 'right',
      render: (row) => (
        <span className="inline-flex items-baseline gap-1.5">
          <SignedValue value={row.pnl} />
          {row.pnl_kind && <span className="text-[11px] text-gray-400">{PNL_KIND_LABELS[row.pnl_kind] ?? row.pnl_kind}</span>}
        </span>
      ),
    },
  ];
}







// -----------------------------------------------------------
// MarketHolders (default export)
// -----------------------------------------------------------
//
// `market` is the /markets/<id> document; a row opens the
// holder's wallet page.
//
// Used by:
//   - MarketDetail
// -----------------------------------------------------------

export default function MarketHolders({ market }) {

  const navigate = useNavigate();
  const holders = market.holders;
  const [first, second] = market.outcomes ?? [];


  if (!holders?.ready) {
    return (
      <Panel title="Top holders">
        <EmptyState tone="pending" icon={HourglassTopRoundedIcon} title="The holders are still being computed">
          Positions by wallet appear once the initial analytics aggregate backfill finishes — then
          the 20 largest holders on each side show up here, with their PnL.
        </EmptyState>
      </Panel>
    );
  }


  const sides = [
    { key: 'long', title: `Long positions — "${first ?? 'Outcome 1'}"`, rows: holders.long ?? [] },
    { key: 'short', title: `Short positions — "${second ?? 'Outcome 2'}"`, rows: holders.short ?? [] },
  ];

  return (
    <Panel
      title="Top holders"
      subtitle="The 20 largest net positions on each side · PnL net of on-chain fees"
    >
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        {sides.map((side) => (
          <div key={side.key} className="min-w-0">
            <h3 className="m-0 mb-1.5 text-[13px] font-semibold text-gray-700">{side.title}</h3>
            <DataTable
              columns={holderColumns(side.key)}
              rows={side.rows}
              rowKey={(row) => row.address}
              onRowClick={(row) => navigate(`/wallets/${row.address}`)}
              dense
              empty={<EmptyState compact title="No holders">There are no open positions on this side.</EmptyState>}
            />
          </div>
        ))}
      </div>
    </Panel>
  );
}
