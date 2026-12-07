// -----------------------------------------------------------
//  [*] Tests — Wallet page: the backend contract of its two
//  reads
//
//  Every response variant against each endpoint the wallet
//  page reads, the other answering its happy path, the page
//  at /wallets/{skilled trader}:
//
//    /wallets/{address}         — the profile and the
//                                 positions grid read it alike
//                                 (with their own queries), so
//                                 both get the variant; its 404
//                                 is the page's own "Wallet not
//                                 found", every other failure
//                                 the red QueryError under the
//                                 heading, its loading the
//                                 "Loading the wallet…"
//                                 spinner
//    /wallets/{address}/trades  — the QueryError in place of
//                                 the fills table, its spinner
//
//  The heading stands in every state — an answer whose
//  address is no string (a bare string or number, the wrong
//  container, a body without fields, null leaves, swapped
//  types) included.
// -----------------------------------------------------------

import { expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { describeEndpointContract, expectQueryError, SAYS } from '../../support/backend/contract';
import { renderRouted } from '../../support/c/router';
import { section } from '../../support/c/reading';
import * as f from '../../support/backend/fixtures';
import WalletDetail from '@/systemPages/AdminPages/WalletDetail/WalletDetail';


// Where the page stands for every variant
const ROUTE = `/wallets/${f.WALLET_SHARP}`;







// -----------------------------------------------------------
// renderWallet
// -----------------------------------------------------------
//
// Mounts the page on its route pattern at the skilled trader,
// as the guard renders it.
//
// Used by:
//   - both matrices below
// -----------------------------------------------------------

const renderWallet = () => renderRouted(<WalletDetail authData={f.me()} />, { route: ROUTE, path: '/wallets/:address' });







// -----------------------------------------------------------
// heading
// -----------------------------------------------------------
//
// The page's h1 with the short address — drawn before the
// profile is in, so it stands in every state of the fills.
//
// Used by:
//   - the fills' matrix — its chrome
// -----------------------------------------------------------

const heading = () => screen.getByRole('heading', { level: 1, name: 'Wallet 0x5a5a…5a5a' });







// -----------------------------------------------------------
// GET /wallets/{address}
// -----------------------------------------------------------
//
// The profile and the positions grid alike: the page's own
// 404, the QueryError for every other failure, an answer
// without a string address standing.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/wallets/:address',
  fixture: f.walletDetail(f.WALLET_SHARP),
  route: ROUTE,
  render: () => renderWallet(),
  chrome: () => screen.getByRole('heading', { level: 1, name: /^Wallet/ }),
  loaded: async () => {
    expect(await screen.findByRole('heading', { level: 2, name: 'Research scores' })).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: f.QUESTION_RESOLVED })).toBeInTheDocument();
  },
  failed: async (says) => {
    if (says.summary === SAYS.notFound) {
      expect(await screen.findByText('Wallet not found')).toBeInTheDocument();
      return;
    }
    await expectQueryError(says);
  },
  loading: () => screen.queryByText('Loading the wallet…'),
});







// -----------------------------------------------------------
// GET /wallets/{address}/trades
// -----------------------------------------------------------
//
// The fills table's first page, the profile and the
// positions loaded.
// -----------------------------------------------------------

describeEndpointContract({
  path: '/wallets/:address/trades',
  fixture: f.walletTrades(f.WALLET_SHARP),
  route: ROUTE,
  render: () => renderWallet(),
  chrome: heading,
  loaded: async () => {
    expect(await screen.findByText(/^Showing 2 fills/)).toBeInTheDocument();
  },
  failed: async (says) => {
    await screen.findByRole('heading', { level: 2, name: 'Fills' });
    const panel = section('Fills');
    expect(await within(panel).findByText(says.summary)).toBeInTheDocument();
    if (says.detail) expect(within(panel).getByText(says.detail)).toBeInTheDocument();
  },
  loading: () => within(section('Fills')).queryByRole('progressbar'),
});
