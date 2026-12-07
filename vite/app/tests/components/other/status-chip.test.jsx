// -----------------------------------------------------------
//  [*] Tests — StatusChip, the small state label
//
//  A state is never color alone: every tone carries its own
//  icon next to the word (good — a check, warn — a warning,
//  bad — an error, info — an info sign, neutral — a dash),
//  on the tone's soft tint; an unknown tone reads as neutral.
//  A custom icon replaces the tone's, `spin` rotates it,
//  `title` is the native tooltip, and the small size (tiles,
//  table cells) draws a smaller icon.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, within } from '@testing-library/react';
import HourglassTopRoundedIcon from '@mui/icons-material/HourglassTopRounded';
import { renderPage } from '../../support/render';
import StatusChip from '@/components/Other/StatusChip/StatusChip';


// Per tone: the icon it draws and the tint it sits on
const TONES = [
  ['good', 'CheckCircleRoundedIcon', 'bg-good-soft'],
  ['warn', 'WarningAmberRoundedIcon', 'bg-warn-soft'],
  ['bad', 'ErrorRoundedIcon', 'bg-bad-soft'],
  ['info', 'InfoRoundedIcon', 'bg-info-soft'],
  ['neutral', 'RemoveCircleOutlineRoundedIcon', 'bg-gray-100'],
];







// -----------------------------------------------------------
// Tones
// -----------------------------------------------------------
//
// The icon is the non-color channel; the tint has no
// accessible handle, so its class is the witness.
// -----------------------------------------------------------

describe('StatusChip — tones', () => {

  it.each(TONES)('%s shows its own icon beside the word, on its tint', (tone, icon, tint) => {
    renderPage(<StatusChip tone={tone} label="Status" />);
    const chip = screen.getByText('Status');

    expect(within(chip).getByTestId(icon)).toBeInTheDocument();
    expect(chip).toHaveClass(tint);
  });


  it('an unknown tone, or none at all, reads as neutral', () => {
    renderPage(<><StatusChip tone="purple" label="Odd" /><StatusChip label="No tone" /></>);

    expect(within(screen.getByText('Odd')).getByTestId('RemoveCircleOutlineRoundedIcon')).toBeInTheDocument();
    expect(within(screen.getByText('No tone')).getByTestId('RemoveCircleOutlineRoundedIcon')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Options
// -----------------------------------------------------------
//
// The icon override, the spinner, the tooltip, the size.
// -----------------------------------------------------------

describe('StatusChip — options', () => {

  it('a custom icon replaces the tone\'s — an hourglass for "waiting"', () => {
    renderPage(<StatusChip tone="info" label="Waiting" icon={HourglassTopRoundedIcon} />);
    const chip = screen.getByText('Waiting');

    expect(within(chip).getByTestId('HourglassTopRoundedIcon')).toBeInTheDocument();
    expect(within(chip).queryByTestId('InfoRoundedIcon')).toBeNull();
  });


  it('spin rotates the icon — a run in progress — and only then', () => {
    renderPage(<><StatusChip tone="info" label="Running" spin /><StatusChip tone="info" label="Queued" /></>);

    expect(within(screen.getByText('Running')).getByTestId('InfoRoundedIcon')).toHaveClass('animate-spin');
    expect(within(screen.getByText('Queued')).getByTestId('InfoRoundedIcon')).not.toHaveClass('animate-spin');
  });


  it('title becomes the native tooltip — the full error text — and is absent otherwise', () => {
    renderPage(<><StatusChip tone="bad" label="Error" title="eth_getLogs timed out" /><StatusChip tone="good" label="Running" /></>);

    expect(screen.getByText('Error')).toHaveAttribute('title', 'eth_getLogs timed out');
    expect(screen.getByText('Running')).not.toHaveAttribute('title');
  });


  it('the small size draws a smaller icon than the default', () => {
    renderPage(<><StatusChip tone="good" label="Small" size="small" /><StatusChip tone="good" label="Normal" /></>);

    expect(getComputedStyle(within(screen.getByText('Small')).getByTestId('CheckCircleRoundedIcon')).fontSize).toBe('14px');
    expect(getComputedStyle(within(screen.getByText('Normal')).getByTestId('CheckCircleRoundedIcon')).fontSize).toBe('16px');
  });
});
