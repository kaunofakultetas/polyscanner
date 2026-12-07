// -----------------------------------------------------------
//  [*] MarketDetail — MarketHeader
//
//  The market's identity card, next to its stats: every
//  outcome with its ERC-1155 token id (the winner marked
//  once resolved), the condition id, how and when it was
//  resolved, its event, the catalog source, and the market
//  description (collapsed beyond a few lines).
//
//  Resolution sources: "chain" (a ConditionResolution event —
//  block and time known) or "catalog" (the downloaded tape's
//  snapshot — payout known, time not). A split payout has no
//  single winner; its payout vector is shown instead.
//
//  Split into (root component last):
//
//    SOURCE_LABELS    — gamma / chain / tape as readable names
//    DetailRow        — one label / value row
//    OutcomeList      — outcomes + token ids + winner badge
//    resolutionText   — the resolution sentence
//    Description      — the collapsible description
//    MarketHeader     — the panel (default export)
//
//  Used by:
//    - MarketDetail
// -----------------------------------------------------------

import { useState } from 'react';
import { Button } from '@mui/material';
import EmojiEventsRoundedIcon from '@mui/icons-material/EmojiEventsRounded';

import Panel from '@/components/Admin/Widget/Panel';
import HexId from '@/components/Other/HexId/HexId';
import { EMPTY, formatNumber } from '@/utils/format';
import { formatDateTime } from '@/utils/timestamps';


// Where the catalog entry came from
const SOURCE_LABELS = {
  gamma: 'Polymarket Gamma catalog',
  chain: 'Discovered on chain',
  tape: 'Known only from tape trades',
};

// Descriptions longer than this start collapsed
const DESCRIPTION_PREVIEW = 320;







// -----------------------------------------------------------
// DetailRow
// -----------------------------------------------------------
//
// A label column (fixed width from `sm` up, stacked on
// phones) and its value.
//
// Used by:
//   - MarketHeader (below)
// -----------------------------------------------------------

function DetailRow({ label, children }) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-baseline gap-0.5 sm:gap-3 py-2 border-b border-gray-100 last:border-b-0">
      <div className="sm:w-[128px] shrink-0 text-[13px] font-medium text-gray-500">{label}</div>
      <div className="min-w-0 text-sm text-gray-800">{children}</div>
    </div>
  );
}







// -----------------------------------------------------------
// OutcomeList
// -----------------------------------------------------------
//
// One line per outcome token: index, name, token id (copy),
// and a trophy badge on the winner.
//
// Used by:
//   - MarketHeader (below)
// -----------------------------------------------------------

function OutcomeList({ tokens, outcomes, winningIndex }) {

  const list = tokens?.length
    ? tokens
    : (outcomes ?? []).map((outcome, index) => ({ outcome_index: index, outcome, token_id: null }));

  return (
    <div className="flex flex-col gap-1.5">
      {list.map((token) => (
        <div key={token.outcome_index} className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
          <span className="text-[11px] font-semibold text-gray-400 tabular-nums">{token.outcome_index + 1}.</span>
          <span className="font-semibold text-gray-900">{token.outcome}</span>
          {winningIndex === token.outcome_index && (
            <span className="inline-flex items-center gap-0.5 rounded-full bg-good-soft px-2 py-px text-[11px] font-semibold text-good-ink">
              <EmojiEventsRoundedIcon sx={{ fontSize: 13 }} /> Winner
            </span>
          )}
          {token.token_id && <HexId value={token.token_id} head={8} tail={6} />}
        </div>
      ))}
    </div>
  );
}







// -----------------------------------------------------------
// resolutionText
// -----------------------------------------------------------
//
// The resolution as a sentence: winner (or the split payout
// vector), when (chain resolutions only) and the source.
//
// Used by:
//   - MarketHeader (below)
// -----------------------------------------------------------

function resolutionText(resolution) {

  if (!resolution) return 'Not resolved yet';

  const outcome = resolution.winning_outcome
    ? `"${resolution.winning_outcome}" won`
    : `split payout (${(resolution.payout_numerators ?? []).join(' : ')})`;
  const when = resolution.resolved_at ? ` · ${formatDateTime(resolution.resolved_at)}` : '';
  const block = resolution.resolved_block ? ` · block #${formatNumber(resolution.resolved_block)}` : '';
  const source = resolution.source === 'chain' ? 'chain' : 'catalog';

  return `Resolved: ${outcome}${when}${block} (source: ${source})`;
}







// -----------------------------------------------------------
// Description
// -----------------------------------------------------------
//
// The market's resolution rules text, pre-wrapped; long ones
// start collapsed with a "Show all" toggle.
//
// Used by:
//   - MarketHeader (below)
// -----------------------------------------------------------

function Description({ text }) {

  const [open, setOpen] = useState(false);
  if (!text) return <span className="text-gray-400">{EMPTY}</span>;

  const long = text.length > DESCRIPTION_PREVIEW;
  const shown = long && !open ? `${text.slice(0, DESCRIPTION_PREVIEW).trimEnd()}…` : text;

  return (
    <div>
      <p className="m-0 whitespace-pre-line leading-relaxed text-gray-700">{shown}</p>
      {long && (
        <Button size="small" onClick={() => setOpen(!open)} sx={{ mt: 0.5, px: 0.5, minWidth: 0 }}>
          {open ? 'Show less' : 'Show all'}
        </Button>
      )}
    </div>
  );
}







// -----------------------------------------------------------
// MarketHeader (default export)
// -----------------------------------------------------------
//
// `market` is the /markets/<id> document.
//
// Used by:
//   - MarketDetail
// -----------------------------------------------------------

export default function MarketHeader({ market, className = '' }) {

  const event = market.event;
  const showEvent = event && event.title && event.title !== market.question;

  return (
    <Panel title="Market details" className={className}>
      <DetailRow label="Outcomes">
        <OutcomeList tokens={market.tokens} outcomes={market.outcomes} winningIndex={market.resolution?.winning_index} />
      </DetailRow>

      <DetailRow label="Resolution">{resolutionText(market.resolution)}</DetailRow>

      <DetailRow label="Condition id">
        <HexId value={market.condition_id} head={12} tail={10} />
      </DetailRow>

      {showEvent && (
        <DetailRow label="Event">
          <span className="font-medium">{event.title}</span>
        </DetailRow>
      )}

      <DetailRow label="Source">
        {SOURCE_LABELS[market.source] ?? market.source ?? EMPTY}
        {market.neg_risk && <span className="text-gray-500"> · neg-risk market</span>}
      </DetailRow>

      <DetailRow label="Description">
        <Description text={market.description} />
      </DetailRow>
    </Panel>
  );
}
