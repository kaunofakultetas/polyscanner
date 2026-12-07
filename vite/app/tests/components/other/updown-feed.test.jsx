// -----------------------------------------------------------
//  [*] Tests — UpdownFeed, the Binance reference feed pills
//
//  One pill per symbol of the up/down routes' feed, in the
//  display order of the assets whatever order the API keys
//  them in: the asset, its last close when the answer carries
//  one (five decimals under 10, two above), the lag of the
//  newest 1 s bar; HYPE — priced off the USD-M perpetual —
//  says "perp" and why in its tooltip; a stale feed (lag over
//  10 s) carries a "Stale" warning chip. An empty feed
//  draws nothing; an asset the table does not know still
//  shows. The fixture feeds of the live and health routes
//  read as the live windows and the system page show them.
//
//  The tooltip names the last 1 s bar in the viewer's local
//  time, as every other time on screen — never by the API's
//  raw UTC text.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import * as f from '../../support/backend/fixtures';
import UpdownFeed from '@/components/Other/UpdownFeed/UpdownFeed';


// The live route's feed, its keys in reverse — the pills
// still come in display order
const LIVE_FEED = f.updownLive().feed;
const REVERSED = Object.fromEntries(Object.entries(LIVE_FEED).reverse());







// -----------------------------------------------------------
// pill
// -----------------------------------------------------------
//
// The list item of one asset — found by the asset's ticker,
// which leads every pill.
//
// Used by:
//   - the tests below
// -----------------------------------------------------------

function pill(asset) {
  return screen.getAllByRole('listitem').find((item) => within(item).queryByText(asset, { exact: true }));
}







// -----------------------------------------------------------
// The pills
// -----------------------------------------------------------
//
// Order, close, lag, venue, staleness.
// -----------------------------------------------------------

describe('UpdownFeed — the pills', () => {

  it('draws one pill per symbol in the assets\' display order, whatever order the API keys them in', () => {
    renderPage(<UpdownFeed feed={REVERSED} />);

    expect(screen.getAllByRole('listitem').map((item) => within(item).getAllByText(/\S/)[0].textContent)).toEqual(['BTC', 'ETH', 'HYPE']);
  });


  it('shows each asset\'s last close and the lag of its newest 1 s bar', () => {
    renderPage(<UpdownFeed feed={LIVE_FEED} />);

    expect(pill('BTC')).toHaveTextContent('BTC112,450.51.2 s');
    expect(pill('ETH')).toHaveTextContent('ETH4,021.371.2 s');
  });


  it('marks the perpetual-priced HYPE as "perp", saying why in its tooltip', () => {
    renderPage(<UpdownFeed feed={LIVE_FEED} />);

    expect(within(pill('HYPE')).getByText('perp')).toBeInTheDocument();
    expect(pill('HYPE').getAttribute('title')).toMatch(/^HYPEUSDT — USD-M perpetual \(Binance has no HYPE spot pair\) · last 1 s price /);
    expect(pill('BTC').getAttribute('title')).toMatch(/^BTCUSDT · last 1 s price /);
    expect(within(pill('BTC')).queryByText('perp')).toBeNull();
  });


  it('gives a close under 10 five decimals', () => {
    renderPage(<UpdownFeed feed={{ DOGEUSDT: { ...LIVE_FEED.BTCUSDT, asset: 'DOGE', close: 0.19234 }, XRPUSDT: { ...LIVE_FEED.BTCUSDT, asset: 'XRP', close: 2.5 } }} />);

    expect(pill('DOGE')).toHaveTextContent('0.19234');
    expect(pill('XRP')).toHaveTextContent('XRP2.51.2 s');
  });


  it('a stale feed carries the "Stale" warning; a fresh one none', () => {
    renderPage(<UpdownFeed feed={{ ...LIVE_FEED, ETHUSDT: { ...LIVE_FEED.ETHUSDT, lag_s: 14.2, stale: true } }} />);

    expect(within(pill('ETH')).getByText('Stale')).toBeInTheDocument();
    expect(pill('ETH')).toHaveTextContent('14 s');
    expect(within(pill('BTC')).queryByText('Stale')).toBeNull();
  });


  it('leaves the close out when the answer carries none, and prints a dash for an unknown lag', () => {
    const { close: _close, ...noClose } = LIVE_FEED.BTCUSDT;
    renderPage(<UpdownFeed feed={{ BTCUSDT: noClose, ETHUSDT: { ...LIVE_FEED.ETHUSDT, close: null, lag_s: null } }} />);

    expect(pill('BTC')).toHaveTextContent(/^BTC1\.2 s$/);
    expect(pill('ETH')).toHaveTextContent(/^ETH—$/);
  });


  it('says so in the tooltip when the feed reports no 1 s bar yet', () => {
    renderPage(<UpdownFeed feed={{ BTCUSDT: { ...LIVE_FEED.BTCUSDT, last: null } }} />);

    expect(pill('BTC')).toHaveAttribute('title', 'BTCUSDT · last 1 s price —');
  });


  it('the health route\'s feed reads the same way', () => {
    renderPage(<UpdownFeed feed={f.updownHealth().feed} />);

    expect(screen.getAllByRole('listitem')).toHaveLength(3);
    expect(pill('HYPE')).toHaveTextContent('HYPE41.821.2 sperp');
  });


  it('still shows an asset the table does not know', () => {
    renderPage(<UpdownFeed feed={{ ...LIVE_FEED, PEPEUSDT: { ...LIVE_FEED.BTCUSDT, asset: 'PEPE', close: 0.0000123 } }} />);

    expect(pill('PEPE')).toBeDefined();
    expect(screen.getAllByRole('listitem')).toHaveLength(4);
  });


  it('names the last 1 s bar in local time in the tooltip', () => {
    renderPage(<UpdownFeed feed={LIVE_FEED} />);

    const title = pill('BTC').getAttribute('title');
    expect(title).not.toContain('T11:59:58Z');
    expect(title).toContain('13:59:58');
  });
});







// -----------------------------------------------------------
// No feed
// -----------------------------------------------------------
//
// An answer without a feed draws nothing at all.
// -----------------------------------------------------------

describe('UpdownFeed — no feed', () => {

  it('draws nothing for an empty feed, null or nothing', () => {
    const { container } = renderPage(<><UpdownFeed feed={{}} /><UpdownFeed feed={null} /><UpdownFeed /></>);

    expect(container).toBeEmptyDOMElement();
  });
});
