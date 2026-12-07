// -----------------------------------------------------------
//  [*] Other — HexId
//
//  How every long hex identifier appears: wallet addresses,
//  condition ids, token ids, transaction hashes. Shortened
//  to head and tail in monospace with the full value in a
//  tooltip, an optional internal link (a wallet → its page),
//  a copy button and an optional Polygonscan link.
//
//  Copying works on plain-http deployments too: the async
//  Clipboard API only exists in secure contexts (https,
//  localhost), so there is a hidden-textarea fallback.
//
//  Clicks on the link / buttons never bubble — HexIds sit
//  inside clickable table rows.
//
//  Split into (root component last):
//
//    EXPLORER_PATHS — Polygonscan URL prefix per kind
//    copyText       — clipboard write with the fallback
//    CopyButton     — the small copy icon + toast
//    HexId          — the identifier itself (default export)
//
//  Used by:
//    - FillsTable, MarketHeader, MarketHolders,
//      MarketSmartMoney, WalletProfile, Leaderboard,
//      LiveDeviations, WalletsSection, ScannerSection,
//      PersistenceSection
//    - UpdownWindow, UpdownHealthPanel — market, creator and
//      unknown-creator ids
// -----------------------------------------------------------

import { Link } from 'react-router-dom';
import { IconButton, Tooltip } from '@mui/material';
import toast from 'react-hot-toast';
import ContentCopyRoundedIcon from '@mui/icons-material/ContentCopyRounded';
import OpenInNewRoundedIcon from '@mui/icons-material/OpenInNewRounded';
import { EMPTY, shortHex } from '@/utils/format';


// Polygonscan pages per identifier kind (condition and token
// ids have no page of their own there)
const EXPLORER_PATHS = {
  address: 'https://polygonscan.com/address/',
  tx: 'https://polygonscan.com/tx/',
};







// -----------------------------------------------------------
// copyText
// -----------------------------------------------------------
//
// Writes text to the clipboard: the Clipboard API when the
// page is a secure context, else a throwaway textarea and
// the legacy execCommand copy. Resolves true on success,
// false when even the fallback fails.
//
// Used by:
//   - CopyButton (below)
// -----------------------------------------------------------

async function copyText(text) {

  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      // Permission denied — fall through to the legacy path
    }
  }


  const area = document.createElement('textarea');
  area.value = text;
  area.setAttribute('readonly', '');
  area.style.position = 'fixed';
  area.style.opacity = '0';
  document.body.appendChild(area);
  area.select();
  const copied = document.execCommand('copy');
  document.body.removeChild(area);
  return copied;
}







// -----------------------------------------------------------
// CopyButton
// -----------------------------------------------------------
//
// The small grey copy icon; confirms with a short toast.
//
// Used by:
//   - HexId (below)
// -----------------------------------------------------------

function CopyButton({ value }) {

  const onClick = async (event) => {
    event.stopPropagation();
    const copied = await copyText(value);
    if (copied) toast.success('Copied', { duration: 1500 });
    else toast.error('Could not copy');
  };


  return (
    <Tooltip title="Copy">
      <IconButton size="small" onClick={onClick} aria-label="Copy" sx={{ p: '3px', color: 'rgb(156,163,175)', '&:hover': { color: 'primary.main' } }}>
        <ContentCopyRoundedIcon sx={{ fontSize: 14 }} />
      </IconButton>
    </Tooltip>
  );
}







// -----------------------------------------------------------
// HexId (default export)
// -----------------------------------------------------------
//
// Shows `value` cut to `head` and `tail` characters (six
// and four unless the caller asks for others), or whole when
// `full` is set. `to` makes it an internal link (a wallet
// links to its own page); `explorer` names the Polygonscan
// page kind, address or tx, and adds the button that opens
// it there; `copy` (on by default) shows the copy button.
// No value renders a grey EMPTY.
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function HexId({ value, to, explorer, head = 6, tail = 4, full = false, copy = true, className = '' }) {

  if (!value) {
    return <span className="text-gray-400">{EMPTY}</span>;
  }


  const text = full ? value : shortHex(value, head, tail);
  const label = <span className={`font-mono text-[12.5px] ${full ? 'break-all' : 'whitespace-nowrap'}`}>{text}</span>;

  return (
    <span className={`inline-flex items-center gap-0.5 min-w-0 align-middle ${className}`}>
      <Tooltip title={<span className="font-mono text-xs break-all">{value}</span>}>
        {to ? (
          <Link to={to} onClick={(event) => event.stopPropagation()} className="text-primary no-underline hover:underline min-w-0">
            {label}
          </Link>
        ) : (
          <span className="text-gray-700 min-w-0">{label}</span>
        )}
      </Tooltip>

      {copy && <CopyButton value={value} />}

      {explorer && EXPLORER_PATHS[explorer] && (
        <Tooltip title="Open in Polygonscan">
          <IconButton
            size="small"
            component="a"
            href={`${EXPLORER_PATHS[explorer]}${value}`}
            target="_blank"
            rel="noopener noreferrer"
            onClick={(event) => event.stopPropagation()}
            aria-label="Open in Polygonscan"
            sx={{ p: '3px', color: 'rgb(156,163,175)', '&:hover': { color: 'primary.main' } }}
          >
            <OpenInNewRoundedIcon sx={{ fontSize: 14 }} />
          </IconButton>
        </Tooltip>
      )}
    </span>
  );
}
