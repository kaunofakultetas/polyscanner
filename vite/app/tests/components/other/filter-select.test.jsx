// -----------------------------------------------------------
//  [*] Tests — FilterSelect, the filter rows' dropdown
//
//  A small labelled dropdown, controlled from outside: it
//  shows the current option's label — the empty "all" option
//  included, its label always sitting on the outline so an
//  empty value still reads — opens on the options in their
//  order, and hands the chosen option's VALUE (not an event)
//  to onChange. A disabled option is listed but cannot be
//  picked. A grey hint under the field explains the current
//  choice and describes the field for assistive tech. The
//  menu is capped at 420 px, so long lists scroll inside it;
//  the field is 220 px wide unless the caller says otherwise.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { useState } from 'react';
import { screen, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { CATEGORIES } from '@/utils/constants';
import FilterSelect from '@/components/Other/FilterSelect/FilterSelect';


// The category filter of the markets page: "all" first, then
// the categories, one of them disabled for the test
const OPTIONS = [
  { value: '', label: 'All categories' },
  ...CATEGORIES.map((c) => ({ ...c, disabled: c.value === 'weather' })),
];







// -----------------------------------------------------------
// CategoryFilter
// -----------------------------------------------------------
//
// The dropdown as a page holds it — the value in the page's
// state, every change reported to the test as well.
//
// Used by:
//   - the choosing group (below)
// -----------------------------------------------------------

function CategoryFilter({ onChange }) {

  const [value, setValue] = useState('');

  return (
    <FilterSelect
      label="Category"
      value={value}
      options={OPTIONS}
      onChange={(next) => {
        onChange(next);
        setValue(next);
      }}
    />
  );
}







// -----------------------------------------------------------
// The field
// -----------------------------------------------------------
//
// What it shows before anything is chosen.
// -----------------------------------------------------------

describe('FilterSelect — the field', () => {

  it('shows the current option\'s label — the empty "all" option too — named by its label', () => {
    renderPage(<FilterSelect label="Category" value="" options={OPTIONS} onChange={() => {}} />);
    const field = screen.getByRole('combobox', { name: /Category/ });

    expect(field).toHaveTextContent('All categories');
  });


  it('keeps the label on the outline even while the value is empty', () => {
    renderPage(<FilterSelect label="Category" value="" options={OPTIONS} onChange={() => {}} />);

    expect(screen.getByText('Category', { selector: 'label' })).toHaveAttribute('data-shrink', 'true');
  });


  it('shows the hint under the field and describes the field with it', () => {
    renderPage(<FilterSelect label="Price" value="last" options={[{ value: 'last', label: 'Last trade' }]} onChange={() => {}} hint="uses future information" />);

    expect(screen.getByText('uses future information')).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: /Price/ })).toHaveAccessibleDescription('uses future information');
  });


  it('is 220 px wide unless the caller names a width', () => {
    renderPage(
      <>
        <FilterSelect label="Plain" value="" options={OPTIONS} onChange={() => {}} />
        <FilterSelect label="Narrow" value="" options={OPTIONS} onChange={() => {}} width={160} />
      </>,
    );

    expect(getComputedStyle(screen.getByText('Plain', { selector: 'label' }).closest('.MuiFormControl-root')).width).toBe('220px');
    expect(getComputedStyle(screen.getByText('Narrow', { selector: 'label' }).closest('.MuiFormControl-root')).width).toBe('160px');
  });
});







// -----------------------------------------------------------
// Choosing
// -----------------------------------------------------------
//
// The menu, the value handed back, the disabled option.
// -----------------------------------------------------------

describe('FilterSelect — choosing', () => {

  it('opens on every option in order, the current one selected', async () => {
    const { user } = renderPage(<CategoryFilter onChange={() => {}} />);

    await user.click(screen.getByRole('combobox', { name: /Category/ }));
    const options = within(screen.getByRole('listbox')).getAllByRole('option');

    expect(options.map((option) => option.textContent)).toEqual(OPTIONS.map((option) => option.label));
    expect(options[0]).toHaveAttribute('aria-selected', 'true');
  });


  it('hands the chosen option\'s value to onChange and shows its label', async () => {
    const onChange = vi.fn();
    const { user } = renderPage(<CategoryFilter onChange={onChange} />);

    await user.click(screen.getByRole('combobox', { name: /Category/ }));
    await user.click(screen.getByRole('option', { name: 'Sports' }));

    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledWith('sports');
    expect(screen.getByRole('combobox', { name: /Category/ })).toHaveTextContent('Sports');
  });


  it('lists a disabled option without letting it be picked', async () => {
    const { user } = renderPage(<CategoryFilter onChange={() => {}} />);

    await user.click(screen.getByRole('combobox', { name: /Category/ }));

    expect(screen.getByRole('option', { name: 'Weather' })).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByRole('option', { name: 'Sports' })).not.toHaveAttribute('aria-disabled');
  });


  it('caps the menu at 420 px, so a long list scrolls inside it', async () => {
    const { user } = renderPage(<CategoryFilter onChange={() => {}} />);

    await user.click(screen.getByRole('combobox', { name: /Category/ }));

    expect(getComputedStyle(screen.getByRole('listbox').closest('.MuiPaper-root')).maxHeight).toBe('420px');
  });
});
