// -----------------------------------------------------------
//  [*] Tests — IOSSwitch, the iOS-style toggle
//
//  A styled MUI switch that takes the usual Switch props: it
//  is a switch for assistive tech, named by its input label,
//  reporting whether it is on; a click hands onChange the
//  change event (its target checked), a controlled switch
//  follows its `checked`, a disabled one cannot be flipped.
//  Its track is light grey when off and the house burgundy
//  when on — the look the pause, enable and compression
//  switches of the system page share.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { useState } from 'react';
import { screen } from '@testing-library/react';
import { renderPage } from '../../support/render';
import IOSSwitch from '@/components/Other/IOSSwitch/IOSSwitch';







// -----------------------------------------------------------
// PauseSwitch
// -----------------------------------------------------------
//
// The switch as a panel holds it — its position in the
// panel's state, every change reported to the test as well.
//
// Used by:
//   - the tests below
// -----------------------------------------------------------

function PauseSwitch({ onChange, initial = false }) {

  const [checked, setChecked] = useState(initial);

  return (
    <IOSSwitch
      checked={checked}
      onChange={(event) => {
        onChange(event.target.checked);
        setChecked(event.target.checked);
      }}
      slotProps={{ input: { 'aria-label': 'Pause the live tail' } }}
    />
  );
}







// -----------------------------------------------------------
// trackOf
// -----------------------------------------------------------
//
// The track drawn behind the thumb — the switch's color has
// no accessible handle, the track's computed style is the
// witness.
//
// Used by:
//   - the look test (below)
// -----------------------------------------------------------

function trackOf(input) {
  return input.closest('.MuiSwitch-root').querySelector('.MuiSwitch-track');
}







// -----------------------------------------------------------
// The switch
// -----------------------------------------------------------
//
// Role, name, state, flipping, the disabled switch, the look.
// -----------------------------------------------------------

describe('IOSSwitch', () => {

  it('is a switch named by its label, reporting whether it is on', () => {
    renderPage(<PauseSwitch onChange={() => {}} initial />);

    expect(screen.getByRole('switch', { name: 'Pause the live tail' })).toBeChecked();
  });


  it('a click hands onChange the new position, and the controlled switch follows', async () => {
    const onChange = vi.fn();
    const { user } = renderPage(<PauseSwitch onChange={onChange} />);
    const toggle = screen.getByRole('switch', { name: 'Pause the live tail' });

    await user.click(toggle);
    expect(onChange).toHaveBeenLastCalledWith(true);
    expect(toggle).toBeChecked();

    await user.click(toggle);
    expect(onChange).toHaveBeenLastCalledWith(false);
    expect(toggle).not.toBeChecked();
  });


  it('a switch whose owner does not move it stays where it is — the event still asked for the new position', async () => {
    const asked = [];
    const { user } = renderPage(<IOSSwitch checked={false} onChange={(event) => asked.push(event.target.checked)} slotProps={{ input: { 'aria-label': 'Compression' } }} />);

    await user.click(screen.getByRole('switch', { name: 'Compression' }));

    expect(asked).toEqual([true]);
    expect(screen.getByRole('switch', { name: 'Compression' })).not.toBeChecked();
  });


  it('a disabled switch cannot be flipped — it takes no pointer at all', async () => {
    const onChange = vi.fn();
    const { user } = renderPage(<IOSSwitch checked disabled onChange={onChange} slotProps={{ input: { 'aria-label': 'Job' } }} />);
    const toggle = screen.getByRole('switch', { name: 'Job' });

    expect(toggle).toBeDisabled();
    await expect(user.click(toggle)).rejects.toThrow(/pointer-events: none/);
    expect(onChange).not.toHaveBeenCalled();
    expect(toggle).toBeChecked();
  });


  it('its track is light grey when off and the house burgundy when on', () => {
    renderPage(
      <>
        <IOSSwitch checked={false} onChange={() => {}} slotProps={{ input: { 'aria-label': 'Off' } }} />
        <IOSSwitch checked onChange={() => {}} slotProps={{ input: { 'aria-label': 'On' } }} />
      </>,
    );

    expect(getComputedStyle(trackOf(screen.getByRole('switch', { name: 'Off' }))).backgroundColor).toBe('rgb(233, 233, 234)');
    expect(getComputedStyle(trackOf(screen.getByRole('switch', { name: 'On' }))).backgroundColor).toBe('rgb(123, 0, 63)');
  });
});
