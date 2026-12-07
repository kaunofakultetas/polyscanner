// -----------------------------------------------------------
//  [*] Tests — UniversalModal, the shared modal
//
//  The modal on its own inside the production frame: its
//  header (the title as a heading, the description, the ×),
//  its body, the variants' icons and confirm colors, the
//  stock "Confirm" / "Cancel" pair against custom
//  actions, the loading state, an async onConfirm awaited
//  before closeOnConfirm shuts it, the three ways to dismiss
//  it (backdrop — unless closeOnBackdropClick is off —,
//  Escape, ×) and what happens without an onClose, the page
//  behind it hidden from assistive tech, the focus moved
//  into it, and its sizing (500 px by default, 90 % of the
//  screen when full width, the caller's sx last).
//
//  Assistive tech meets it as a dialog named by its title (the
//  Paper carries the role — MUI's Modal root is only
//  role="presentation"), its × button named "Close".
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { settle } from '../../support/backend/contract';
import { UniversalModal } from '@/components/Other/UniversalModal';


// The question every test asks
const TITLE = 'Pause the live tail?';







// -----------------------------------------------------------
// paper
// -----------------------------------------------------------
//
// The modal's box — the Paper around its title, found from
// the title, so the sizing tests do not lean on the dialog
// role the accessibility group checks on its own.
//
// Used by:
//   - the content and sizing groups (below)
// -----------------------------------------------------------

function paper(title = TITLE) {
  return screen.getByRole('heading', { level: 2, name: title }).closest('.MuiPaper-root');
}







// -----------------------------------------------------------
// closeButton
// -----------------------------------------------------------
//
// The × in the header — found by its icon, so the
// accessibility group can check its name on its own.
//
// Used by:
//   - the content, actions and dismissal groups (below)
// -----------------------------------------------------------

function closeButton() {
  return screen.getByTestId('CloseIcon').closest('button');
}







// -----------------------------------------------------------
// backdrop
// -----------------------------------------------------------
//
// The blurred backdrop a click outside the box lands on — the
// Modal's first child, hidden from assistive tech, with no
// role of its own.
//
// Used by:
//   - the dismissal group (below)
// -----------------------------------------------------------

function backdrop() {
  return document.querySelector('.MuiBackdrop-root');
}







// -----------------------------------------------------------
// Content
// -----------------------------------------------------------
//
// The header, the body, the page behind it.
// -----------------------------------------------------------

describe('UniversalModal — content', () => {

  it('shows the title as a heading, the description under it and the body', () => {
    renderPage(
      <UniversalModal open onClose={() => {}} title={TITLE} description="The live tail stops after its current step.">
        <p>The backfill goes on.</p>
      </UniversalModal>,
    );
    const box = paper();

    expect(within(box).getByText('The live tail stops after its current step.')).toBeInTheDocument();
    expect(within(box).getByText('The backfill goes on.')).toBeInTheDocument();
    expect(within(box).getByTestId('CloseIcon')).toBeInTheDocument();
  });


  it('renders nothing while closed', () => {
    renderPage(<UniversalModal open={false} onClose={() => {}} title={TITLE} />);

    expect(screen.queryByRole('heading', { name: TITLE })).toBeNull();
    expect(screen.queryByRole('button')).toBeNull();
  });


  it('the × can be hidden', () => {
    renderPage(<UniversalModal open onClose={() => {}} title={TITLE} showCloseButton={false} />);

    expect(screen.queryByTestId('CloseIcon')).toBeNull();
  });


  it('hides the page behind it from assistive tech while open', () => {
    renderPage(<><button type="button">Background</button><UniversalModal open onClose={() => {}} title={TITLE} /></>);

    expect(screen.queryByRole('button', { name: 'Background' })).toBeNull();
    expect(screen.getByRole('button', { name: 'Background', hidden: true })).toBeInTheDocument();
  });


  it('moves the focus into itself when it opens', () => {
    renderPage(<><button type="button">Background</button><UniversalModal open onClose={() => {}} title={TITLE} /></>);

    expect(paper()).toContainElement(document.activeElement);
  });


  it('is exposed to assistive tech as a dialog named by its title', () => {
    renderPage(<UniversalModal open onClose={() => {}} title={TITLE} />);

    expect(screen.getByRole('dialog', { name: TITLE })).toBeInTheDocument();
  });


  it('names its × button', () => {
    renderPage(<UniversalModal open onClose={() => {}} title={TITLE} />);

    expect(closeButton()).toHaveAccessibleName('Close');
  });
});







// -----------------------------------------------------------
// Variants
// -----------------------------------------------------------
//
// The header icon and the confirm button's color — the color
// has no accessible handle, MUI's color class is the witness.
// -----------------------------------------------------------

describe('UniversalModal — variants', () => {

  it.each([
    ['danger', 'ErrorOutlineIcon', 'MuiButton-colorError'],
    ['warning', 'WarningAmberIcon', 'MuiButton-colorWarning'],
    ['info', 'InfoOutlinedIcon', 'MuiButton-colorInfo'],
    ['success', 'CheckCircleOutlineIcon', 'MuiButton-colorSuccess'],
  ])('%s shows its icon and colors the confirm button', (variant, icon, color) => {
    renderPage(<UniversalModal open onClose={() => {}} title={TITLE} variant={variant} />);

    expect(within(paper()).getByTestId(icon)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Confirm' })).toHaveClass(color);
  });


  it('the default variant — and one it does not know — has no icon and a primary confirm button', () => {
    const icons = ['ErrorOutlineIcon', 'WarningAmberIcon', 'InfoOutlinedIcon', 'CheckCircleOutlineIcon'];
    for (const variant of [undefined, 'sparkly']) {
      const { unmount } = renderPage(<UniversalModal open onClose={() => {}} title={TITLE} variant={variant} />);
      expect(icons.filter((icon) => screen.queryByTestId(icon))).toEqual([]);
      expect(screen.getByRole('button', { name: 'Confirm' })).toHaveClass('MuiButton-colorPrimary');
      unmount();
    }
  });
});







// -----------------------------------------------------------
// Actions
// -----------------------------------------------------------
//
// The stock pair, custom actions, the handlers, loading.
// -----------------------------------------------------------

describe('UniversalModal — actions', () => {

  it('offers "Cancel" and "Confirm" by default, with custom texts when given', () => {
    const { unmount } = renderPage(<UniversalModal open onClose={() => {}} title={TITLE} />);
    expect(within(paper()).getAllByRole('button').map((button) => button.textContent)).toEqual(['', 'Cancel', 'Confirm']);
    unmount();

    renderPage(<UniversalModal open onClose={() => {}} title={TITLE} confirmText="Pause" cancelText="Keep running" />);
    expect(screen.getByRole('button', { name: 'Pause' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Keep running' })).toBeInTheDocument();
  });


  it('custom actions replace the stock pair', () => {
    renderPage(<UniversalModal open onClose={() => {}} title={TITLE} actions={<button type="button">Custom action</button>} />);

    expect(screen.getByRole('button', { name: 'Custom action' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Confirm' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Cancel' })).toBeNull();
  });


  it('showCancel and showConfirm hide each stock button; both off leaves only the ×', () => {
    const { unmount } = renderPage(<UniversalModal open onClose={() => {}} title={TITLE} showCancel={false} />);
    expect(screen.getByRole('button', { name: 'Confirm' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Cancel' })).toBeNull();
    unmount();

    renderPage(<UniversalModal open onClose={() => {}} title={TITLE} showCancel={false} showConfirm={false} />);
    expect(within(paper()).getAllByRole('button')).toEqual([closeButton()]);
  });


  it('"Confirm" runs onConfirm, then closes; "Cancel" runs onCancel, then closes', async () => {
    const calls = [];
    const props = { onConfirm: () => calls.push('confirm'), onCancel: () => calls.push('cancel'), onClose: () => calls.push('close') };
    const { user, unmount } = renderPage(<UniversalModal open title={TITLE} {...props} />);
    await user.click(screen.getByRole('button', { name: 'Confirm' }));
    await waitFor(() => expect(calls).toEqual(['confirm', 'close']));
    unmount();

    calls.length = 0;
    const second = renderPage(<UniversalModal open title={TITLE} {...props} />);
    await second.user.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(calls).toEqual(['cancel', 'close']);
  });


  it('both stock buttons close without handlers of their own', async () => {
    const onClose = vi.fn();
    const { user } = renderPage(<UniversalModal open onClose={onClose} title={TITLE} />);

    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    await user.click(screen.getByRole('button', { name: 'Confirm' }));

    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(2));
  });


  it('awaits an async onConfirm before closing', async () => {
    let finish;
    const onConfirm = vi.fn(() => new Promise((resolve) => { finish = resolve; }));
    const onClose = vi.fn();
    const { user } = renderPage(<UniversalModal open onClose={onClose} onConfirm={onConfirm} title={TITLE} />);

    await user.click(screen.getByRole('button', { name: 'Confirm' }));
    await settle(50);
    expect(onConfirm).toHaveBeenCalledTimes(1);
    expect(onClose).not.toHaveBeenCalled();

    await act(async () => finish());
    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1));
  });


  it('closeOnConfirm={false} runs onConfirm and stays open', async () => {
    const onConfirm = vi.fn();
    const onClose = vi.fn();
    const { user } = renderPage(<UniversalModal open onClose={onClose} onConfirm={onConfirm} title={TITLE} closeOnConfirm={false} />);

    await user.click(screen.getByRole('button', { name: 'Confirm' }));
    await settle(50);

    expect(onConfirm).toHaveBeenCalledTimes(1);
    expect(onClose).not.toHaveBeenCalled();
  });


  it('confirmDisabled greys out "Confirm" only', () => {
    renderPage(<UniversalModal open onClose={() => {}} title={TITLE} confirmDisabled />);

    expect(screen.getByRole('button', { name: 'Confirm' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Cancel' })).toBeEnabled();
  });


  it('loading disables both buttons and spins inside "Confirm"', () => {
    renderPage(<UniversalModal open onClose={() => {}} title={TITLE} loading />);
    const confirm = screen.getByRole('button', { name: 'Confirm' });

    expect(confirm).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Cancel' })).toBeDisabled();
    expect(within(confirm).getByRole('progressbar')).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Dismissal
// -----------------------------------------------------------
//
// The backdrop, Escape and the ×; and a modal whose owner
// gives it no onClose.
// -----------------------------------------------------------

describe('UniversalModal — dismissal', () => {

  it('the backdrop, Escape and the × each close it', async () => {
    const closes = [vi.fn(), vi.fn(), vi.fn()];

    const first = renderPage(<UniversalModal open onClose={closes[0]} title={TITLE} />);
    fireEvent.click(backdrop());
    expect(closes[0]).toHaveBeenCalledTimes(1);
    first.unmount();

    const second = renderPage(<UniversalModal open onClose={closes[1]} title={TITLE} />);
    await second.user.keyboard('{Escape}');
    expect(closes[1]).toHaveBeenCalledTimes(1);
    second.unmount();

    const third = renderPage(<UniversalModal open onClose={closes[2]} title={TITLE} />);
    await third.user.click(closeButton());
    expect(closes[2]).toHaveBeenCalledTimes(1);
  });


  it('closeOnBackdropClick={false} ignores the backdrop, while Escape still closes', async () => {
    const onClose = vi.fn();
    const { user } = renderPage(<UniversalModal open onClose={onClose} title={TITLE} closeOnBackdropClick={false} />);

    fireEvent.click(backdrop());
    expect(onClose).not.toHaveBeenCalled();

    await user.keyboard('{Escape}');
    expect(onClose).toHaveBeenCalledTimes(1);
  });


  it('without an onClose, nothing closes it — and nothing breaks', async () => {
    const { user } = renderPage(<UniversalModal open title={TITLE} />);

    fireEvent.click(backdrop());
    await user.keyboard('{Escape}');
    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    await user.click(screen.getByRole('button', { name: 'Confirm' }));
    await settle(50);

    expect(paper()).toBeInTheDocument();
  });
});







// -----------------------------------------------------------
// Sizing
// -----------------------------------------------------------
//
// The box is an sx rule — its computed style is the witness.
// -----------------------------------------------------------

describe('UniversalModal — sizing', () => {

  it('sizes to its content: at most 500 px wide, at least 300 px, at most 90 % of the screen high, scrolling inside', () => {
    renderPage(<UniversalModal open onClose={() => {}} title={TITLE} />);
    const style = getComputedStyle(paper());

    expect(style.width).toBe('auto');
    expect(style.maxWidth).toBe('500px');
    expect(style.minWidth).toBe('300px');
    // 90vh of jsdom's 768 px window
    expect(style.maxHeight).toBe('691.2px');
    expect(style.overflow).toBe('auto');
  });


  it('maxWidth widens it and fullWidth stretches it to 90 % of the screen', () => {
    renderPage(<UniversalModal open onClose={() => {}} title={TITLE} maxWidth={900} fullWidth />);
    const style = getComputedStyle(paper());

    expect(style.maxWidth).toBe('900px');
    expect(style.width).toBe('90%');
  });


  it('the caller\'s sx has the last word on the box, contentSx on the body', () => {
    renderPage(
      <UniversalModal open onClose={() => {}} title={TITLE} sx={{ maxWidth: 1100 }} contentSx={{ padding: '7px' }}>
        <p>Body</p>
      </UniversalModal>,
    );

    expect(getComputedStyle(paper()).maxWidth).toBe('1100px');
    expect(getComputedStyle(screen.getByText('Body').parentElement).padding).toBe('7px');
  });
});
