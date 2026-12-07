// -----------------------------------------------------------
//  [*] Tests — UpdownFlags, a live window's flags
//
//  Each flag of a live crypto up/down window as a small
//  StatusChip: its label, its tone (and so its icon) and a
//  tooltip saying what the flag does to the fair value; in
//  the order the API lists them. A flag the table does not
//  know is shown raw in a neutral chip, so a new backend flag
//  is never hidden. No flags renders nothing, or a dash when
//  asked. The fixture windows' flags read as the live table
//  shows them.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import * as f from '../../support/backend/fixtures';
import { UPDOWN_FLAGS } from '@/utils/constants';
import UpdownFlags from '@/components/Other/UpdownFlags/UpdownFlags';


// The icon StatusChip draws per tone
const TONE_ICONS = {
  good: 'CheckCircleRoundedIcon',
  warn: 'WarningAmberRoundedIcon',
  bad: 'ErrorRoundedIcon',
  info: 'InfoRoundedIcon',
  neutral: 'RemoveCircleOutlineRoundedIcon',
};







// -----------------------------------------------------------
// The flags
// -----------------------------------------------------------
//
// Label, tone and meaning per flag; the order kept.
// -----------------------------------------------------------

describe('UpdownFlags — the flags', () => {

  it('shows the upcoming window\'s flags in the API\'s order — "Not started yet", "No fills"', () => {
    const upcoming = f.updownLive().windows[1];
    const { container } = renderPage(<UpdownFlags flags={upcoming.flags} />);

    expect(container).toHaveTextContent(/^Not started yetNo fills$/);
    expect(screen.getByText('Not started yet')).toHaveAttribute('title', 'The window opens within the next 5 min; until it starts the fair value is 0.5');
  });


  it('gives every known flag its label, its tone\'s icon and what it means for the fair value', () => {
    renderPage(<UpdownFlags flags={Object.keys(UPDOWN_FLAGS)} />);

    for (const [flag, config] of Object.entries(UPDOWN_FLAGS)) {
      const chip = screen.getByText(config.label);
      expect(chip, flag).toHaveAttribute('title', config.hint);
      expect(within(chip).getByTestId(TONE_ICONS[config.tone]), flag).toBeInTheDocument();
    }
  });


  it('warns about an ambiguous start', () => {
    renderPage(<UpdownFlags flags={['ambiguous_start']} />);

    expect(within(screen.getByText('Ambiguous start')).getByTestId('WarningAmberRoundedIcon')).toBeInTheDocument();
  });


  it('shows a flag it does not know raw, in a neutral chip that names it', () => {
    renderPage(<UpdownFlags flags={['oracle_disputed']} />);
    const chip = screen.getByText('oracle_disputed');

    expect(chip).toHaveAttribute('title', 'oracle_disputed');
    expect(within(chip).getByTestId('RemoveCircleOutlineRoundedIcon')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// No flags
// -----------------------------------------------------------
//
// A window with nothing to flag — the open fixture window.
// -----------------------------------------------------------

describe('UpdownFlags — no flags', () => {

  it('renders nothing for an empty list, null or nothing', () => {
    const { container } = renderPage(<><UpdownFlags flags={f.updownLive().windows[0].flags} /><UpdownFlags flags={null} /><UpdownFlags /></>);

    expect(container).toBeEmptyDOMElement();
  });


  it('renders a dash when the cell asks for one', () => {
    renderPage(<UpdownFlags flags={[]} empty />);

    expect(screen.getByText('—')).toBeInTheDocument();
  });
});
