// -----------------------------------------------------------
//  [*] Other — LogoMark
//
//  The Polyscanner mark: three candlesticks in a rounded
//  square (the favicon's drawing, public/favicon.svg), as
//  inline SVG so it can switch colors:
//    - "onBrand" — white square, burgundy candles, for the
//                  burgundy top bar
//    - "brand"   — burgundy square, white candles, for white
//                  cards (the login card)
//
//  Used by:
//    - Navbar — the home link
//    - Login — the card header
// -----------------------------------------------------------







// -----------------------------------------------------------
// LogoMark (default export)
// -----------------------------------------------------------
//
// `size` in px; decorative (aria-hidden) — the wordmark next
// to it carries the name.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function LogoMark({ variant = 'brand', size = 32 }) {

  const square = variant === 'onBrand' ? '#ffffff' : '#7B003F';
  const ink = variant === 'onBrand' ? '#7B003F' : '#ffffff';

  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" className="shrink-0 block">
      <rect width="64" height="64" rx="14" fill={square} />
      <g stroke={ink} strokeWidth="3" strokeLinecap="round">
        <line x1="18" y1="16" x2="18" y2="46" />
        <line x1="32" y1="12" x2="32" y2="40" />
        <line x1="46" y1="22" x2="46" y2="52" />
      </g>
      <rect x="13" y="23" width="10" height="15" rx="2.5" fill={ink} />
      <rect x="27" y="17" width="10" height="16" rx="2.5" fill={square} stroke={ink} strokeWidth="3" />
      <rect x="41" y="29" width="10" height="16" rx="2.5" fill={ink} />
    </svg>
  );
}
