// -----------------------------------------------------------
//  [*] Tests — HexId, how every long hex identifier appears
//
//  Wallet addresses, condition ids, transaction hashes: cut
//  to head and tail in monospace (the full value in a
//  tooltip, or whole when asked), a grey dash for none; an
//  internal link when the caller names one (a wallet → its
//  page), plain text otherwise. The copy button copies the
//  FULL value and says "Copied" — through the Clipboard
//  API in a secure context, through a hidden text field on a
//  plain-http deployment or when the browser refuses the
//  clipboard — or "Could not copy". An address or a
//  transaction opens its Polygonscan page in a new tab; an id
//  Polygonscan has no page for gets no link. HexIds sit in
//  clickable table rows, so no click on the link or the
//  buttons reaches the row.
// -----------------------------------------------------------

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { act, screen } from '@testing-library/react';
import { Route, Routes } from 'react-router-dom';
import toast, { Toaster } from 'react-hot-toast';
import { renderPage } from '../../support/render';
import * as f from '../../support/backend/fixtures';
import HexId from '@/components/Other/HexId/HexId';


// The fixture wallet and a fill's transaction hash
const ADDRESS = f.WALLET_SHARP;
const TX = f.marketTrades().trades[0].tx_hash;


// react-hot-toast keeps its toasts in a store of its own —
// every test starts with none on it
beforeEach(() => {
  act(() => toast.remove());
});

// The legacy copy command, where a test installed one
afterEach(() => {
  delete document.execCommand;
});







// -----------------------------------------------------------
// secureContext
// -----------------------------------------------------------
//
// Makes the page a secure context (https, localhost) — where
// the Clipboard API exists. jsdom reports none; undone by
// setup.js' unstubAllGlobals.
//
// Used by:
//   - the copying and clickable-row groups (below)
// -----------------------------------------------------------

function secureContext() {
  vi.stubGlobal('isSecureContext', true);
}







// -----------------------------------------------------------
// legacyCopy
// -----------------------------------------------------------
//
// Installs the browsers' old copy command, answering
// `copies` (true: the copy happened); the returned list holds
// the text of the hidden field each time it was asked to
// copy. jsdom has no such command; removed after each test.
//
// Used by:
//   - the copying group (below)
// -----------------------------------------------------------

function legacyCopy(copies = true) {
  const copied = [];
  Object.defineProperty(document, 'execCommand', {
    configurable: true,
    writable: true,
    value: vi.fn((command) => {
      copied.push({ command, text: document.querySelector('textarea')?.value });
      return copies;
    }),
  });
  return copied;
}







// -----------------------------------------------------------
// The identifier
// -----------------------------------------------------------
//
// Shortened text, the full value in the tooltip, the link.
// -----------------------------------------------------------

describe('HexId — the identifier', () => {

  it('shows an address cut to head and tail, the full value in its tooltip', async () => {
    const { user } = renderPage(<HexId value={ADDRESS} copy={false} />);

    await user.hover(screen.getByText('0x5a5a…5a5a'));

    expect(await screen.findByRole('tooltip')).toHaveTextContent(ADDRESS);
  });


  it('takes another head and tail when told, and never cuts a full one', () => {
    renderPage(<><HexId value={f.MARKET_OPEN} head={8} tail={6} copy={false} /><HexId value={f.MARKET_RESOLVED} full copy={false} /></>);

    expect(screen.getByText('0xa1a1a1…a1a1a1')).toBeInTheDocument();
    expect(screen.getByText(f.MARKET_RESOLVED)).toBeInTheDocument();
  });


  it('shows a value short enough to read whole', () => {
    renderPage(<HexId value="0x1234abcd" copy={false} />);

    expect(screen.getByText('0x1234abcd')).toBeInTheDocument();
  });


  it('is a grey dash with no buttons for no value', () => {
    renderPage(<HexId value={null} explorer="address" />);

    expect(screen.getByText('—')).toHaveClass('text-gray-400');
    expect(screen.queryByRole('button')).toBeNull();
    expect(screen.queryByRole('link')).toBeNull();
  });


  it('links inside the app when told — a wallet to its page', async () => {
    const { user } = renderPage(
      <Routes>
        <Route path="/" element={<HexId value={ADDRESS} to={`/wallets/${ADDRESS}`} copy={false} />} />
        <Route path="/wallets/:address" element={<p>Wallet page</p>} />
      </Routes>,
    );
    const link = screen.getByRole('link', { name: '0x5a5a…5a5a' });

    expect(link).toHaveAttribute('href', `/wallets/${ADDRESS}`);
    await user.click(link);
    expect(await screen.findByText('Wallet page')).toBeInTheDocument();
  });


  it('is plain text without a link', () => {
    renderPage(<HexId value={ADDRESS} copy={false} />);

    expect(screen.queryByRole('link')).toBeNull();
    expect(screen.getByText('0x5a5a…5a5a')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Copying
// -----------------------------------------------------------
//
// The full value to the clipboard, by whichever way the page
// allows, and the toast that says how it went.
// -----------------------------------------------------------

describe('HexId — copying', () => {

  it('copies the FULL value through the Clipboard API in a secure context, and says "Copied"', async () => {
    secureContext();
    const { user } = renderPage(<><HexId value={ADDRESS} /><Toaster /></>);
    const writeText = vi.spyOn(navigator.clipboard, 'writeText');

    await user.click(screen.getByRole('button', { name: 'Copy' }));

    expect(writeText).toHaveBeenCalledWith(ADDRESS);
    expect(await navigator.clipboard.readText()).toBe(ADDRESS);
    expect(await screen.findByText('Copied')).toBeInTheDocument();
  });


  it('copies through a hidden text field on a plain-http deployment — the field gone again afterwards', async () => {
    const copied = legacyCopy();
    const { user } = renderPage(<><HexId value={TX} explorer="tx" /><Toaster /></>);
    const writeText = vi.spyOn(navigator.clipboard, 'writeText');

    await user.click(screen.getByRole('button', { name: 'Copy' }));

    expect(copied).toEqual([{ command: 'copy', text: TX }]);
    expect(writeText).not.toHaveBeenCalled();
    expect(document.querySelector('textarea')).toBeNull();
    expect(await screen.findByText('Copied')).toBeInTheDocument();
  });


  it('falls back to the hidden field when the browser refuses the clipboard', async () => {
    secureContext();
    const copied = legacyCopy();
    const { user } = renderPage(<><HexId value={ADDRESS} /><Toaster /></>);
    vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValue(new DOMException('denied', 'NotAllowedError'));

    await user.click(screen.getByRole('button', { name: 'Copy' }));

    expect(await screen.findByText('Copied')).toBeInTheDocument();
    expect(copied).toEqual([{ command: 'copy', text: ADDRESS }]);
  });


  it('says "Could not copy" when the copy fails', async () => {
    legacyCopy(false);
    const { user } = renderPage(<><HexId value={ADDRESS} /><Toaster /></>);

    await user.click(screen.getByRole('button', { name: 'Copy' }));

    expect(await screen.findByText('Could not copy')).toBeInTheDocument();
    expect(screen.queryByText('Copied')).toBeNull();
  });


  it('offers no copy button when told not to', () => {
    renderPage(<HexId value={ADDRESS} copy={false} />);

    expect(screen.queryByRole('button', { name: 'Copy' })).toBeNull();
  });
});







// -----------------------------------------------------------
// Polygonscan
// -----------------------------------------------------------
//
// The block explorer's page for an address or a transaction.
// -----------------------------------------------------------

describe('HexId — Polygonscan', () => {

  it('opens an address\'s Polygonscan page in a new tab', () => {
    renderPage(<HexId value={ADDRESS} explorer="address" />);
    const link = screen.getByRole('link', { name: 'Open in Polygonscan' });

    expect(link).toHaveAttribute('href', `https://polygonscan.com/address/${ADDRESS}`);
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');
  });


  it('opens a transaction\'s Polygonscan page', () => {
    renderPage(<HexId value={TX} explorer="tx" />);

    expect(screen.getByRole('link', { name: 'Open in Polygonscan' })).toHaveAttribute('href', `https://polygonscan.com/tx/${TX}`);
  });


  it('gives an id Polygonscan has no page for no link — a condition id, a token id', () => {
    renderPage(<><HexId value={f.MARKET_OPEN} explorer="condition" /><HexId value={f.MARKET_UPDOWN} /></>);

    expect(screen.queryByRole('link')).toBeNull();
  });
});







// -----------------------------------------------------------
// Inside a clickable row
// -----------------------------------------------------------
//
// The tables' rows open a page on click; a HexId's own
// controls must not.
// -----------------------------------------------------------

describe('HexId — inside a clickable row', () => {

  it('no click on the link, the copy button or the Polygonscan link reaches the row', async () => {
    secureContext();
    const row = vi.fn();
    const { user } = renderPage(
      <Routes>
        <Route path="/" element={<div onClick={row}><HexId value={ADDRESS} to={`/wallets/${ADDRESS}`} explorer="address" /></div>} />
        <Route path="/wallets/:address" element={<p>Wallet page</p>} />
      </Routes>,
    );
    const explorer = screen.getByRole('link', { name: 'Open in Polygonscan' });
    // the browser would open a new tab — jsdom has none to open
    explorer.addEventListener('click', (event) => event.preventDefault());

    await user.click(screen.getByRole('button', { name: 'Copy' }));
    await user.click(explorer);
    await user.click(screen.getByRole('link', { name: '0x5a5a…5a5a' }));

    expect(await screen.findByText('Wallet page')).toBeInTheDocument();
    expect(row).not.toHaveBeenCalled();
  });
});
