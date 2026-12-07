// -----------------------------------------------------------
//  [*] Tests — PageLoading, "content is loading"
//
//  The filler a page or panel shows while its FIRST answer is
//  on the way: a spinner, an optional label under it, never
//  shorter than its minimum height (200 px unless the caller
//  names another), so a bare panel does not collapse around
//  the spinner.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import { renderPage } from '../../support/render';
import PageLoading from '@/components/Other/PageLoading/PageLoading';







// -----------------------------------------------------------
// The filler
// -----------------------------------------------------------
//
// Spinner, label, minimum height.
// -----------------------------------------------------------

describe('PageLoading', () => {

  it('shows a spinner, and the label under it when there is one', () => {
    const { unmount } = renderPage(<PageLoading label="Loading the study…" />);
    expect(screen.getByRole('progressbar')).toBeInTheDocument();
    expect(screen.getByText('Loading the study…')).toBeInTheDocument();
    unmount();

    const { container } = renderPage(<PageLoading />);
    expect(screen.getByRole('progressbar')).toBeInTheDocument();
    expect(container.textContent).toBe('');
  });


  it('is never shorter than 200 px — or the minimum the caller names', () => {
    renderPage(<><PageLoading label="Normal" /><PageLoading label="Tall" minHeight={320} /></>);

    expect(screen.getByText('Normal').parentElement).toHaveStyle({ minHeight: '200px' });
    expect(screen.getByText('Tall').parentElement).toHaveStyle({ minHeight: '320px' });
  });
});
