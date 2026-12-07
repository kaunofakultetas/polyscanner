// -----------------------------------------------------------
//  [*] Tests — RefreshStamp, how old the live numbers are
//
//  The small grey note of an auto-refreshing page: before the
//  first answer "Loading…", after it "Updated HH:MM:SS"
//  in the viewer's time (Europe/Vilnius here) — and the poll
//  interval, "· every 15 s", when the page polls.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { FIXTURE_NOW } from '../../support/backend/fixtures';
import RefreshStamp from '@/components/Other/RefreshStamp/RefreshStamp';







// -----------------------------------------------------------
// The note
// -----------------------------------------------------------
//
// Before and after the first answer, with and without the
// interval.
// -----------------------------------------------------------

describe('RefreshStamp', () => {

  it('says "Loading…" before the first answer', () => {
    renderPage(<RefreshStamp updatedAt={null} every={15} />);

    expect(screen.getByText('Loading…')).toBeInTheDocument();
    expect(screen.queryByText(/Updated/)).toBeNull();
  });


  it('shows the moment of the last good answer in local time, to the second', () => {
    const { unmount } = renderPage(<RefreshStamp updatedAt={new Date(FIXTURE_NOW)} every={15} />);
    expect(screen.getByText('Updated 14:00:00')).toBeInTheDocument();
    unmount();

    renderPage(<RefreshStamp updatedAt={new Date('2026-07-15T09:05:07Z')} every={15} />);
    expect(screen.getByText('Updated 12:05:07')).toBeInTheDocument();
  });


  it('names the poll interval when the page polls, and nothing when it does not', () => {
    const { unmount } = renderPage(<RefreshStamp updatedAt={new Date(FIXTURE_NOW)} every={30} />);
    expect(screen.getByText('· every 30 s')).toBeInTheDocument();
    unmount();

    const { container } = renderPage(<RefreshStamp updatedAt={new Date(FIXTURE_NOW)} />);
    expect(container.textContent).toBe('Updated 14:00:00');
  });
});
