// -----------------------------------------------------------
//  [*] Tests — WalletSearch (the top bar's search box)
//
//  The search form on its own inside the production frame,
//  the router's location probe beside it: a wallet address
//  (0x + 40 hex) opens the wallet page and a market condition
//  id (0x + 64 hex) the market page — typed or pasted, with
//  stray whitespace and checksum capitals normalized away —
//  after which the box empties for the next search; Enter is
//  the only way to search (the magnifier is decoration, the
//  one button clears); anything else stays put and opens the
//  tooltip naming the two accepted shapes, the field marked
//  invalid and described by it for assistive technology —
//  all of which ends as soon as the text changes or is
//  cleared; an empty or blank box does nothing at all.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { LocationProbe, currentPath } from '../../support/b/router';
import * as f from '../../support/backend/fixtures';
import WalletSearch from '@/components/Navbar/WalletSearch/WalletSearch';


// What the tooltip says after a search it cannot open
const HINT = 'Enter a wallet address (0x + 40 characters) or a market condition id (0x + 64 characters)';

// The field's accessible name
const FIELD = 'Wallet address or market condition id';

// The same identifiers as a user may paste them: checksum
// capitals (an EIP-55 address mixes cases) and whitespace
const SHOUTED_ADDRESS = `  0x${'5A'.repeat(20)}\t`;
const SHOUTED_CONDITION = ` 0x${'A1'.repeat(32)} `;







// -----------------------------------------------------------
// renderSearch
// -----------------------------------------------------------
//
// Mounts the search box with the location probe beside it, at
// the markets list (any page of the app would do — the box
// sits in the bar of every one).
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderSearch(route = '/markets') {
  return renderPage(<><WalletSearch /><LocationProbe /></>, { route });
}







// -----------------------------------------------------------
// field
// -----------------------------------------------------------
//
// The search text field, by its accessible name.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function field() {
  return screen.getByRole('textbox', { name: FIELD });
}







// -----------------------------------------------------------
// search
// -----------------------------------------------------------
//
// Types the text into the field the way a user does (an
// empty text types nothing) and presses Enter — the only way
// the form submits.
//
// Used by:
//   - every test below that searches
// -----------------------------------------------------------

async function search(user, text) {
  await user.click(field());
  if (text) await user.keyboard(text.replace(/[{[]/g, '$&$&'));
  await user.keyboard('{Enter}');
}







// -----------------------------------------------------------
// The box
// -----------------------------------------------------------
//
// What the form is before anyone types: a search landmark
// with one named field, a placeholder hint, browser
// assistance off, and no button.
// -----------------------------------------------------------

describe('WalletSearch — the box', () => {

  it('is a search landmark with one named field and a placeholder hint', () => {
    renderSearch();
    const form = screen.getByRole('search');
    const input = within(form).getByRole('textbox', { name: FIELD });
    expect(input).toHaveAttribute('placeholder', 'Wallet address (0x…)');
    expect(input).toHaveValue('');
  });


  it('keeps spell-checking and autocomplete off — identifiers are not words', () => {
    renderSearch();
    expect(field()).toHaveAttribute('spellcheck', 'false');
    expect(field()).toHaveAttribute('autocomplete', 'off');
  });


  it('has no button while the box is empty — the magnifier is decoration', () => {
    renderSearch();
    expect(screen.queryByRole('button')).toBeNull();
    expect(screen.queryByRole('tooltip')).toBeNull();
  });
});







// -----------------------------------------------------------
// Searching
// -----------------------------------------------------------
//
// Enter opens the page the identifier belongs to; the page
// owns everything after that, "wallet not found" included.
// -----------------------------------------------------------

describe('WalletSearch — searching', () => {

  it('opens the wallet page for a wallet address, then empties the box', async () => {
    const { user } = renderSearch();
    await search(user, f.WALLET_SHARP);
    expect(currentPath()).toBe(`/wallets/${f.WALLET_SHARP}`);
    expect(field()).toHaveValue('');
    expect(screen.queryByRole('button', { name: 'Clear' })).toBeNull();
  });


  it('opens the market page for a market condition id', async () => {
    const { user } = renderSearch();
    await search(user, f.MARKET_RESOLVED);
    expect(currentPath()).toBe(`/markets/${f.MARKET_RESOLVED}`);
    expect(field()).toHaveValue('');
  });


  it('trims a pasted address and lowercases its checksum capitals', async () => {
    const { user } = renderSearch();
    await user.click(field());
    await user.paste(SHOUTED_ADDRESS);
    await user.keyboard('{Enter}');
    expect(currentPath()).toBe(`/wallets/${f.WALLET_SHARP}`);
  });


  it('does the same for a condition id typed in capitals', async () => {
    const { user } = renderSearch();
    await search(user, SHOUTED_CONDITION);
    expect(currentPath()).toBe(`/markets/${f.MARKET_OPEN}`);
  });


  it('takes an uppercase 0X prefix too — the whole text is lowercased', async () => {
    const { user } = renderSearch();
    await search(user, `0X${'7c'.repeat(20)}`);
    expect(currentPath()).toBe(`/wallets/${f.WALLET_CASUAL}`);
  });


  it('opens an address the API does not know all the same — the page says "not found"', async () => {
    const { user } = renderSearch();
    await search(user, f.WALLET_UNKNOWN);
    expect(currentPath()).toBe(`/wallets/${f.WALLET_UNKNOWN}`);
  });


  it('is ready for the next search on the page it opened', async () => {
    const { user } = renderSearch();
    await search(user, f.WALLET_MAKER);
    expect(currentPath()).toBe(`/wallets/${f.WALLET_MAKER}`);

    await search(user, f.MARKET_UPDOWN);
    expect(currentPath()).toBe(`/markets/${f.MARKET_UPDOWN}`);
  });
});







// -----------------------------------------------------------
// Text it cannot open
// -----------------------------------------------------------
//
// Anything but the two identifier shapes keeps the user where
// they are, the text in the box, and opens the tooltip naming
// both shapes — the field marked invalid and described by it;
// changing or clearing the text closes it. A blank box is not
// a search at all.
// -----------------------------------------------------------

describe('WalletSearch — text it cannot open', () => {

  it.each([
    ['a word', 'café'],
    ['a short hex', '0x5a5a'],
    ['an address one character short', `0x${'5a'.repeat(19)}5`],
    ['an address one character long', `0x${'5a'.repeat(20)}5`],
    ['a condition id one character short', `0x${'a1'.repeat(31)}a`],
    ['a condition id one character long', `0x${'a1'.repeat(32)}a`],
    ['a non-hex character', `0x${'5a'.repeat(19)}5g`],
    ['an address without its 0x', '5a'.repeat(20)],
    ['an address with a space inside', `0x${'5a'.repeat(10)} ${'5a'.repeat(10)}`],
  ])('stays put and names the accepted shapes for %s', async (_, text) => {
    const { user } = renderSearch();
    await search(user, text);
    expect(await screen.findByRole('tooltip')).toHaveTextContent(HINT);
    expect(currentPath()).toBe('/markets');
    expect(field()).toHaveValue(text);
  });


  it('tells assistive technology the search was rejected', async () => {
    const { user } = renderSearch();
    await search(user, '0x123');
    expect(await screen.findByRole('tooltip')).toHaveTextContent(HINT);
    expect(field()).toBeInvalid();
    expect(field()).toHaveAccessibleDescription(HINT);
  });


  it('closes the tooltip as soon as the text changes, the field no longer marked invalid', async () => {
    const { user } = renderSearch();
    await search(user, '0x123');
    await screen.findByRole('tooltip');

    await user.type(field(), '4');
    await waitFor(() => expect(screen.queryByRole('tooltip')).toBeNull());
    expect(field()).toHaveValue('0x1234');
    expect(field()).not.toBeInvalid();
    expect(field()).not.toHaveAccessibleDescription();
  });


  it('opens the corrected identifier once the user fixes the text', async () => {
    const { user } = renderSearch();
    await search(user, f.WALLET_SHARP.slice(0, -1));
    await screen.findByRole('tooltip');

    await user.type(field(), `${f.WALLET_SHARP.slice(-1)}{Enter}`);
    expect(currentPath()).toBe(`/wallets/${f.WALLET_SHARP}`);
    await waitFor(() => expect(screen.queryByRole('tooltip')).toBeNull());
  });


  it.each([
    ['an empty box', ''],
    ['a box of spaces', '   '],
  ])('does nothing for %s — no tooltip, no navigation', async (_, text) => {
    const { user } = renderSearch();
    await search(user, text);
    expect(screen.queryByRole('tooltip')).toBeNull();
    expect(currentPath()).toBe('/markets');
  });
});







// -----------------------------------------------------------
// Clearing
// -----------------------------------------------------------
//
// The × button ("Clear") exists while there is text; it
// empties the box and closes the tooltip without searching.
// -----------------------------------------------------------

describe('WalletSearch — clearing', () => {

  it('offers "Clear" once there is text, and it empties the box without searching', async () => {
    const { user } = renderSearch();
    await user.type(field(), f.WALLET_SHARP);
    const clear = screen.getByRole('button', { name: 'Clear' });
    expect(clear).toHaveAttribute('type', 'button');

    await user.click(clear);
    expect(field()).toHaveValue('');
    expect(currentPath()).toBe('/markets');
    expect(screen.queryByRole('button', { name: 'Clear' })).toBeNull();
  });


  it('closes the tooltip of a rejected search', async () => {
    const { user } = renderSearch();
    await search(user, 'not an address');
    await screen.findByRole('tooltip');

    await user.click(screen.getByRole('button', { name: 'Clear' }));
    await waitFor(() => expect(screen.queryByRole('tooltip')).toBeNull());
    expect(field()).toHaveValue('');
  });
});
