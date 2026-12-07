// -----------------------------------------------------------
//  [*] Tests — EmptyState, "nothing to show" and why
//
//  The placeholder of an empty table or panel: a headline,
//  the reason in a sentence or two, an optional action under
//  it — never a bare "No rows". The icon is the inbox unless
//  the caller names another; the pending tone (not ready yet,
//  research running) sits the icon on a soft burgundy tint so
//  "wait" reads differently from "empty"; compact tightens it
//  for table cells and small panels.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { screen } from '@testing-library/react';
import HourglassTopRoundedIcon from '@mui/icons-material/HourglassTopRounded';
import { renderPage } from '../../support/render';
import EmptyState from '@/components/Other/EmptyState/EmptyState';







// -----------------------------------------------------------
// The words
// -----------------------------------------------------------
//
// Headline, reason, action.
// -----------------------------------------------------------

describe('EmptyState — the words', () => {

  it('shows the headline, the reason under it and the action under that', async () => {
    const widen = vi.fn();
    const { user } = renderPage(
      <EmptyState title="No fills" action={<button type="button" onClick={widen}>Widen the window</button>}>
        This market had no fills in the past day.
      </EmptyState>,
    );

    expect(screen.getByText('No fills')).toBeInTheDocument();
    expect(screen.getByText('This market had no fills in the past day.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Widen the window' }));
    expect(widen).toHaveBeenCalledTimes(1);
  });


  it('draws only what it is given — no empty headline, reason or action boxes', () => {
    const { container } = renderPage(<EmptyState />);

    expect(container.textContent).toBe('');
    expect(screen.getByTestId('InboxOutlinedIcon')).toBeInTheDocument();
    expect(screen.queryByRole('button')).toBeNull();
  });
});







// -----------------------------------------------------------
// The icon
// -----------------------------------------------------------
//
// Which icon, on which tint, at which size — the tint has no
// accessible handle, its class is the witness.
// -----------------------------------------------------------

describe('EmptyState — the icon', () => {

  it('is the inbox unless the caller names another', () => {
    const { unmount } = renderPage(<EmptyState title="Empty" />);
    expect(screen.getByTestId('InboxOutlinedIcon')).toBeInTheDocument();
    unmount();

    renderPage(<EmptyState title="Study in progress" icon={HourglassTopRoundedIcon} />);
    expect(screen.getByTestId('HourglassTopRoundedIcon')).toBeInTheDocument();
    expect(screen.queryByTestId('InboxOutlinedIcon')).toBeNull();
  });


  it('pending sits the icon on the burgundy tint, neutral on grey', () => {
    renderPage(<><EmptyState title="Waiting" tone="pending" icon={HourglassTopRoundedIcon} /><EmptyState title="Empty" /></>);

    expect(screen.getByTestId('HourglassTopRoundedIcon').parentElement).toHaveClass('text-primary');
    expect(screen.getByTestId('InboxOutlinedIcon').parentElement).toHaveClass('bg-gray-100', 'text-gray-400');
  });


  it('compact draws a smaller icon for table cells', () => {
    renderPage(<><EmptyState title="Small" compact icon={HourglassTopRoundedIcon} /><EmptyState title="Large" /></>);

    expect(getComputedStyle(screen.getByTestId('HourglassTopRoundedIcon')).fontSize).toBe('24px');
    expect(getComputedStyle(screen.getByTestId('InboxOutlinedIcon')).fontSize).toBe('30px');
  });
});
