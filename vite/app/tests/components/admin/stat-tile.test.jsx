// -----------------------------------------------------------
//  [*] Tests — StatTile (the dashboards' headline number)
//
//  The KPI tile on its own inside the production frame, the
//  router's location probe beside it: the label in words
//  alone, the value as the caller formatted it (a zero
//  included) with the exact figure in its native tooltip, the
//  grey context line, the status chip in the corner (its word
//  and its tone's icon — never color alone — and the chip's
//  own icon, spin and tooltip passed through), the loading
//  state that keeps the tile's shape with skeleton bars and
//  holds the status back, and the whole tile as a router link
//  when it is given a route.
//
//  A skeleton bar and a spinning icon have no accessible
//  handle — MUI's and Tailwind's classes are their witnesses.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import AutorenewRoundedIcon from '@mui/icons-material/AutorenewRounded';
import { renderPage } from '../../support/render';
import { LocationProbe, currentPath } from '../../support/b/router';
import StatTile from '@/components/Admin/Widget/StatTile';


// A tile as the overview's pipeline row draws one
const TILE = { label: 'Live tail', value: 'Running', sub: 'Block #96,412,881' };







// -----------------------------------------------------------
// renderTile
// -----------------------------------------------------------
//
// Mounts a tile with the given props (the pipeline tile above
// unless the test overrides them) and the location probe.
//
// Used by:
//   - every test below
// -----------------------------------------------------------

function renderTile(props = {}) {
  return renderPage(<><StatTile {...TILE} {...props} /><LocationProbe /></>, { route: '/' });
}







// -----------------------------------------------------------
// skeletons
// -----------------------------------------------------------
//
// The skeleton bars on screen — MUI's Skeleton has no role or
// name, its class is the only witness of the grey bar.
//
// Used by:
//   - the loading tests (below)
// -----------------------------------------------------------

function skeletons() {
  return document.querySelectorAll('.MuiSkeleton-root');
}







// -----------------------------------------------------------
// The tile
// -----------------------------------------------------------
//
// What a loaded tile shows.
// -----------------------------------------------------------

describe('StatTile — the tile', () => {

  it('shows the label, the value and the grey context line', () => {
    renderTile();
    expect(screen.getByText('Live tail')).toBeInTheDocument();
    expect(screen.getByText('Running')).toBeInTheDocument();
    expect(screen.getByText('Block #96,412,881')).toBeInTheDocument();
    expect(skeletons()).toHaveLength(0);
  });


  it('labels the figure in words alone — no icon beside the label', () => {
    renderTile();
    const label = screen.getByText('Live tail');
    expect(label.parentElement.querySelector('svg')).toBeNull();
  });


  it('names the exact figure behind a compact value in the value\'s native tooltip', () => {
    renderTile({ label: 'Volume', value: '$1.3M', title: '$1,284,530.42', sub: undefined });
    expect(screen.getByText('$1.3M')).toHaveAttribute('title', '$1,284,530.42');
  });


  it('keeps a zero value — only the caller decides what is empty', () => {
    renderTile({ label: 'Failed segments', value: 0, sub: undefined });
    expect(screen.getByText('0')).toBeInTheDocument();
  });


  it('draws no context line without one — the tile holds the label and the value only', () => {
    renderTile({ sub: undefined });
    const tile = screen.getByText('Running').parentElement;
    expect(tile).toHaveTextContent(/^Live tailRunning$/);
  });


  it('shows the status chip in the corner — its word and its tone\'s icon, never color alone', () => {
    renderTile({ status: { tone: 'warn', label: 'Lagging' } });
    const chip = screen.getByText('Lagging');
    expect(within(chip).getByTestId('WarningAmberRoundedIcon')).toBeInTheDocument();
  });


  it('passes the chip\'s own icon, its spin and its native tooltip through', () => {
    renderTile({ status: { tone: 'info', label: 'In progress', icon: AutorenewRoundedIcon, spin: true, title: 'Started 2 min ago' } });
    const chip = screen.getByText('In progress');
    expect(chip).toHaveAttribute('title', 'Started 2 min ago');
    expect(within(chip).getByTestId('AutorenewRoundedIcon')).toHaveClass('animate-spin');
  });
});







// -----------------------------------------------------------
// Loading
// -----------------------------------------------------------
//
// While the first answer is on the way the tile keeps its
// shape: the label stays, skeleton bars stand in for the
// value and the context line, the status waits.
// -----------------------------------------------------------

describe('StatTile — loading', () => {

  it('shows skeleton bars for the value and the context line, the label in place', () => {
    renderTile({ loading: true });
    expect(screen.getByText('Live tail')).toBeInTheDocument();
    expect(screen.queryByText('Running')).toBeNull();
    expect(screen.queryByText('Block #96,412,881')).toBeNull();
    expect(skeletons()).toHaveLength(2);
  });


  it('holds the status chip back until the value is in', () => {
    renderTile({ loading: true, status: { tone: 'good', label: 'Fresh' } });
    expect(screen.queryByText('Fresh')).toBeNull();
  });


  it('draws the context line\'s skeleton even for a tile without one, so a grid of tiles keeps one height', () => {
    renderTile({ loading: true, sub: undefined });
    expect(skeletons()).toHaveLength(2);
  });
});







// -----------------------------------------------------------
// As a link
// -----------------------------------------------------------
//
// `to` makes the whole tile a router link.
// -----------------------------------------------------------

describe('StatTile — as a link', () => {

  it('makes the whole tile one link to its route, named by what it shows', () => {
    renderTile({ to: '/system' });
    const link = screen.getByRole('link');
    expect(link).toHaveAttribute('href', '/system');
    expect(link).toHaveAccessibleName('Live tail Running Block #96,412,881');
  });


  it('takes the user to that route inside the app', async () => {
    const { user } = renderTile({ to: '/system' });
    await user.click(screen.getByText('Running'));
    expect(currentPath()).toBe('/system');
  });


  it('is no link without a route', () => {
    renderTile();
    expect(screen.queryByRole('link')).toBeNull();
  });
});
