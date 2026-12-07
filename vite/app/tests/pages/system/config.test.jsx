// -----------------------------------------------------------
//  [*] Tests — the system page's configuration panel
//  ("Configuration")
//
//  The ingestion settings in effect, read-only, as the
//  control overview reports them: the RPC endpoints (masked
//  by the API — one per line, a dash for none), the
//  eth_getLogs block step, the reorg margin (a single block
//  in the singular), whether on-chain market discovery runs,
//  the chain head, the database size and the approximate
//  trade count, each with the hint under its label; dashes
//  for an overview without a configuration or a database.
//  The panel says where the settings are changed.
// -----------------------------------------------------------

import { describe, it, expect, beforeEach } from 'vitest';
import { within } from '@testing-library/react';
import { given } from '../../support/backend/server';
import { panel, valueAfter } from '../../support/d/screen';
import { clearToasts, overviewWith, renderSystem, systemLoaded } from '../../support/d/system';


// Every test starts with no toast left over from the one
// before
beforeEach(() => {
  clearToasts();
});







// -----------------------------------------------------------
// config
// -----------------------------------------------------------
//
// The configuration panel.
//
// Used by:
//   - setting (below)
//   - every test (below)
// -----------------------------------------------------------

const config = () => panel('Configuration');







// -----------------------------------------------------------
// setting
// -----------------------------------------------------------
//
// The value of one configuration row. A row keeps its hint
// under its label, so the value sits beside the label's
// wrapper.
//
// Used by:
//   - every test (below)
// -----------------------------------------------------------

const setting = (label) => valueAfter(config(), label, { selector: 'div', wrapped: true });







// -----------------------------------------------------------
// renderWith
// -----------------------------------------------------------
//
// Mounts the page with the overview answered by an edited
// copy of the fixture, and waits for it to land.
//
// Used by:
//   - the variation tests
// -----------------------------------------------------------

async function renderWith(edit) {
  given.json('get', '/control/overview', overviewWith(edit));
  renderSystem();
  await systemLoaded();
}







// -----------------------------------------------------------
// The settings
// -----------------------------------------------------------
//
// Each setting as the overview reports it, and the dashes for
// what it leaves out.
// -----------------------------------------------------------

describe('Configuration panel', () => {

  it('says it is read-only and where the settings are changed', async () => {
    renderSystem();
    await systemLoaded();

    expect(within(config()).getByText('Read-only — changed in the .env file and by running runUpdateThisStack.sh')).toBeInTheDocument();
  });


  it('shows every setting in effect, with the hints under the labels', async () => {
    renderSystem();
    await systemLoaded();

    expect(setting('RPC nodes')).toBe('https://polygon.drpc.org');
    expect(setting('Block step')).toBe('100 blocks');
    expect(setting('Confirmations')).toBe('3 blocks');
    expect(setting('On-chain market discovery')).toBe('Enabled');
    expect(setting('Chain head')).toBe('#96,412,883');
    expect(setting('Database size')).toBe('394.0 GB');
    expect(setting('Fills (approx.)')).toBe('1,903,000,000');
    for (const hint of ['Keys hidden', 'The size of one eth_getLogs request', 'The safety margin below the head (reorgs)']) {
      expect(within(config()).getByText(hint)).toBeInTheDocument();
    }
  });


  it('lists every RPC endpoint on its own line, as masked by the API', async () => {
    await renderWith((body) => { body.config.rpc_urls = ['https://polygon.drpc.org', 'https://polygon-mainnet.g.alchemy.com/v2/***']; });

    const endpoints = within(config()).getAllByText(/^https:\/\//);
    expect(endpoints.map((line) => line.textContent)).toEqual(['https://polygon.drpc.org', 'https://polygon-mainnet.g.alchemy.com/v2/***']);
  });


  it('shows a dash when no RPC endpoint is configured', async () => {
    await renderWith((body) => { body.config.rpc_urls = []; });

    expect(setting('RPC nodes')).toBe('—');
  });


  it('counts a reorg margin of a single block in the singular', async () => {
    await renderWith((body) => { body.config.confirmations = 1; });

    expect(setting('Confirmations')).toBe('1 block');
    expect(setting('Block step')).toBe('100 blocks');
  });


  it('says "Disabled" when on-chain market discovery is off', async () => {
    await renderWith((body) => { body.config.discovery_enabled = false; });

    expect(setting('On-chain market discovery')).toBe('Disabled');
  });


  it('shows dashes for an overview without a configuration or a database, and "Unknown" for the head', async () => {
    await renderWith((body) => {
      body.config = null;
      body.database = null;
      body.head_block = null;
    });

    for (const label of ['RPC nodes', 'Block step', 'Confirmations', 'On-chain market discovery', 'Database size', 'Fills (approx.)']) {
      expect(setting(label)).toBe('—');
    }
    expect(setting('Chain head')).toBe('Unknown');
  });
});
