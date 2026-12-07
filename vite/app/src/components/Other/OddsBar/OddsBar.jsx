// -----------------------------------------------------------
//  [*] Other — OddsBar
//
//  A market's price drawn the way a prediction market reads
//  it: one bar split at the price of outcome 1, the burgundy
//  part what the market gives "Yes", the pale rose rest what
//  it gives the other side. It sits next to the number, never
//  instead of it — the bar is decoration for assistive
//  technology (the price beside it carries the value), and
//  an unknown price draws the empty track.
//
//  `value` is the probability (0–1, the API's price of
//  outcome 1); `width` a pixel width or any CSS length (a
//  full-width bar under a figure), `height` its thickness.
//
//  Used by:
//    - Markets — the price column of the market list
//    - MarketStats — under the last price
// -----------------------------------------------------------







// -----------------------------------------------------------
// OddsBar (default export)
// -----------------------------------------------------------
//
// An inline track with the filled share, clamped to 0–1 so a
// price a hair outside the range (a rounding of the last
// trade) still draws.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function OddsBar({ value, width = 48, height = 6, className = '' }) {

  const known = value !== null && value !== undefined && Number.isFinite(Number(value));
  const share = known ? Math.min(1, Math.max(0, Number(value))) : null;

  return (
    <span
      aria-hidden="true"
      className={`relative inline-block align-middle shrink-0 overflow-hidden rounded-full bg-brand-soft ${className}`}
      style={{ width, height }}
    >
      {share !== null && (
        <span className="absolute inset-y-0 left-0 rounded-full bg-primary" style={{ width: `${share * 100}%` }} />
      )}
    </span>
  );
}
