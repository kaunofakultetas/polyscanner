// -----------------------------------------------------------
//  [*] Tests — ConfirmDialog, the step every control action
//      goes through
//
//  The dialog the system page asks through, driven by a
//  `request` the way useControlAction describes an action:
//  closed without one; the question, what will happen, the
//  action's own button, a warning icon unless the request
//  names another variant, the request's content in the body.
//  Confirming runs the action and closes once it is done;
//  while it runs there is a spinner, both buttons are
//  disabled, the × is gone and Escape and the backdrop are
//  ignored, so an action is never left half-watched.
//  "Cancel", Escape, the backdrop and the × close it while
//  nothing runs. A dangerous action asks for a typed phrase:
//  the confirm button stays disabled until it is typed
//  exactly (spaces around it forgiven, case not), Enter in
//  the field confirms once it matches, and every fresh
//  request starts with an empty field.
//
//  The Enter path ends the way the button does: an action
//  confirmed with Enter closes the dialog once it has run,
//  and a second Enter while it runs starts nothing.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { useState } from 'react';
import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { renderPage } from '../../support/render';
import { settle } from '../../support/backend/contract';
import ConfirmDialog from '@/components/Other/ConfirmDialog/ConfirmDialog';


// The question of the stream pause, as the streams panel asks
// it
const TITLE = 'Pause the live tail?';
const DESCRIPTION = 'The live "fills" tail stops after its current step.';







// -----------------------------------------------------------
// pauseRequest
// -----------------------------------------------------------
//
// The request of the stream pause — title, description, the
// "Pause" button and an action that resolves at once —
// with whatever fields the test changes.
//
// Used by:
//   - every group below
// -----------------------------------------------------------

function pauseRequest(fields = {}) {
  return { title: TITLE, description: DESCRIPTION, confirmText: 'Pause', onConfirm: vi.fn(), ...fields };
}







// -----------------------------------------------------------
// heldAction
// -----------------------------------------------------------
//
// An action that runs until the test finishes it — the POST
// still on its way.
//
// Used by:
//   - the confirming and typed-confirmation groups (below)
// -----------------------------------------------------------

function heldAction() {
  let finish;
  const run = vi.fn(() => new Promise((resolve) => { finish = resolve; }));
  return { run, finish: () => act(async () => finish()) };
}







// -----------------------------------------------------------
// System
// -----------------------------------------------------------
//
// The dialog as the system page holds it: the request in the
// page's state, cleared by onClose; every close reported to
// the test.
//
// Used by:
//   - every group below
// -----------------------------------------------------------

function System({ request, onClose = () => {} }) {

  const [current, setCurrent] = useState(request);

  return (
    <ConfirmDialog
      request={current}
      onClose={() => {
        onClose();
        setCurrent(null);
      }}
    />
  );
}







// -----------------------------------------------------------
// question
// -----------------------------------------------------------
//
// The dialog's question as a heading — or null once it is
// closed.
//
// Used by:
//   - every group below
// -----------------------------------------------------------

function question() {
  return screen.queryByRole('heading', { level: 2, name: TITLE });
}







// -----------------------------------------------------------
// Asking
// -----------------------------------------------------------
//
// What the dialog shows for a request.
// -----------------------------------------------------------

describe('ConfirmDialog — asking', () => {

  it('is closed without a request', () => {
    renderPage(<ConfirmDialog request={null} onClose={() => {}} />);

    expect(screen.queryByRole('heading')).toBeNull();
    expect(screen.queryByRole('button')).toBeNull();
  });


  it('asks the request\'s question — what will happen, and the action\'s own button beside "Cancel"', () => {
    renderPage(<System request={pauseRequest()} />);

    expect(question()).toBeInTheDocument();
    expect(screen.getByText(DESCRIPTION)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Pause' })).toBeEnabled();
    expect(screen.getByRole('button', { name: 'Cancel' })).toBeEnabled();
  });


  it('warns by default — the warning icon, a warning-colored button', () => {
    renderPage(<System request={pauseRequest()} />);

    expect(screen.getByTestId('WarningAmberIcon')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Pause' })).toHaveClass('MuiButton-colorWarning');
  });


  it.each([
    ['danger', 'ErrorOutlineIcon', 'MuiButton-colorError'],
    ['info', 'InfoOutlinedIcon', 'MuiButton-colorInfo'],
  ])('takes the request\'s %s variant', (variant, icon, color) => {
    renderPage(<System request={pauseRequest({ variant })} />);

    expect(screen.getByTestId(icon)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Pause' })).toHaveClass(color);
  });


  it('names the button "Confirm" when the request names none', () => {
    renderPage(<System request={pauseRequest({ confirmText: undefined })} />);

    expect(screen.getByRole('button', { name: 'Confirm' })).toBeInTheDocument();
  });


  it('shows the request\'s content in the body — a warning, a form', () => {
    renderPage(<System request={pauseRequest({ content: <p>The backfill goes on, the live tail does not.</p> })} />);

    expect(screen.getByText('The backfill goes on, the live tail does not.')).toBeInTheDocument();
  });


  it('is wider than a plain modal — up to 560 px, 90 % of the screen', () => {
    renderPage(<System request={pauseRequest()} />);
    const style = getComputedStyle(question().closest('.MuiPaper-root'));

    expect(style.maxWidth).toBe('560px');
    expect(style.width).toBe('90%');
  });
});







// -----------------------------------------------------------
// Confirming
// -----------------------------------------------------------
//
// The action runs; the dialog cannot be dismissed meanwhile.
// -----------------------------------------------------------

describe('ConfirmDialog — confirming', () => {

  it('runs the action and closes once it is done', async () => {
    const request = pauseRequest();
    const onClose = vi.fn();
    const { user } = renderPage(<System request={request} onClose={onClose} />);

    await user.click(screen.getByRole('button', { name: 'Pause' }));

    expect(request.onConfirm).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(question()).toBeNull());
    expect(onClose).toHaveBeenCalledTimes(1);
  });


  it('while the action runs: a spinner, both buttons disabled, no × — and Escape and the backdrop are ignored', async () => {
    const action = heldAction();
    const onClose = vi.fn();
    const { user } = renderPage(<System request={pauseRequest({ onConfirm: action.run })} onClose={onClose} />);

    await user.click(screen.getByRole('button', { name: 'Pause' }));

    const confirm = screen.getByRole('button', { name: 'Pause' });
    expect(confirm).toBeDisabled();
    expect(within(confirm).getByRole('progressbar')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Cancel' })).toBeDisabled();
    expect(screen.queryByTestId('CloseIcon')).toBeNull();

    await user.keyboard('{Escape}');
    fireEvent.click(document.querySelector('.MuiBackdrop-root'));
    await settle(50);
    expect(onClose).not.toHaveBeenCalled();
    expect(question()).toBeInTheDocument();

    await action.finish();
    await waitFor(() => expect(question()).toBeNull());
    expect(onClose).toHaveBeenCalledTimes(1);
  });


  it('"Cancel" closes without running the action', async () => {
    const request = pauseRequest();
    const onClose = vi.fn();
    const { user } = renderPage(<System request={request} onClose={onClose} />);

    await user.click(screen.getByRole('button', { name: 'Cancel' }));

    expect(onClose).toHaveBeenCalledTimes(1);
    expect(request.onConfirm).not.toHaveBeenCalled();
    expect(question()).toBeNull();
  });


  it('Escape, the backdrop and the × each close it while nothing runs', async () => {
    const first = renderPage(<System request={pauseRequest()} />);
    await first.user.keyboard('{Escape}');
    expect(question()).toBeNull();
    first.unmount();

    renderPage(<System request={pauseRequest()} />);
    fireEvent.click(document.querySelector('.MuiBackdrop-root'));
    expect(question()).toBeNull();

    const third = renderPage(<System request={pauseRequest()} />);
    await third.user.click(screen.getByTestId('CloseIcon').closest('button'));
    expect(question()).toBeNull();
  });
});







// -----------------------------------------------------------
// Typed confirmation
// -----------------------------------------------------------
//
// A dangerous action asks for its phrase — the stream name,
// the job name — to be typed first.
// -----------------------------------------------------------

describe('ConfirmDialog — typed confirmation', () => {

  it('asks for the phrase — the confirm button disabled until it is typed exactly', async () => {
    const { user } = renderPage(<System request={pauseRequest({ variant: 'danger', confirmPhrase: 'fills' })} />);
    const field = screen.getByRole('textbox');
    const confirm = screen.getByRole('button', { name: 'Pause' });

    expect(screen.getByText(/This is an important action\. To confirm, type/)).toHaveTextContent('This is an important action. To confirm, type fills');
    expect(field).toHaveAttribute('placeholder', 'fills');
    expect(confirm).toBeDisabled();

    await user.type(field, 'fill');
    expect(confirm).toBeDisabled();
    await user.type(field, 's');
    expect(confirm).toBeEnabled();
  });


  it('forgives spaces around the phrase, but not another case', async () => {
    const { user } = renderPage(<System request={pauseRequest({ confirmPhrase: 'fills' })} />);
    const field = screen.getByRole('textbox');
    const confirm = screen.getByRole('button', { name: 'Pause' });

    await user.type(field, '  fills ');
    expect(confirm).toBeEnabled();

    await user.clear(field);
    await user.type(field, 'FILLS');
    expect(confirm).toBeDisabled();
  });


  it('focuses the field when the dialog opens', () => {
    renderPage(<System request={pauseRequest({ confirmPhrase: 'fills' })} />);

    expect(screen.getByRole('textbox')).toHaveFocus();
  });


  it('Enter in the field runs the action once the phrase matches — and not before', async () => {
    const request = pauseRequest({ confirmPhrase: 'fills' });
    const { user } = renderPage(<System request={request} />);
    const field = screen.getByRole('textbox');

    await user.type(field, 'fill{Enter}');
    expect(request.onConfirm).not.toHaveBeenCalled();

    await user.type(field, 's{Enter}');
    expect(request.onConfirm).toHaveBeenCalledTimes(1);
  });


  it('the confirm button runs the action once the phrase matches, and closes', async () => {
    const request = pauseRequest({ confirmPhrase: 'fills' });
    const { user } = renderPage(<System request={request} />);

    await user.type(screen.getByRole('textbox'), 'fills');
    await user.click(screen.getByRole('button', { name: 'Pause' }));

    expect(request.onConfirm).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(question()).toBeNull());
  });


  it('every fresh request starts with an empty field — the confirm button disabled again', async () => {
    const onClose = () => {};
    const { user, rerender } = renderPage(<ConfirmDialog request={pauseRequest({ confirmPhrase: 'fills' })} onClose={onClose} />);
    await user.type(screen.getByRole('textbox'), 'fills');
    expect(screen.getByRole('button', { name: 'Pause' })).toBeEnabled();

    rerender(<ConfirmDialog request={pauseRequest({ confirmPhrase: 'fills' })} onClose={onClose} />);

    expect(screen.getByRole('textbox')).toHaveValue('');
    expect(screen.getByRole('button', { name: 'Pause' })).toBeDisabled();
  });


  it('an action confirmed with Enter closes the dialog once it is done, as the button does', async () => {
    const request = pauseRequest({ confirmPhrase: 'fills' });
    const onClose = vi.fn();
    const { user } = renderPage(<System request={request} onClose={onClose} />);

    await user.type(screen.getByRole('textbox'), 'fills{Enter}');
    await settle(100);

    expect(request.onConfirm).toHaveBeenCalledTimes(1);
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(question()).toBeNull();
  });


  it('a second Enter while the action runs does not start it again', async () => {
    const action = heldAction();
    const { user } = renderPage(<System request={pauseRequest({ confirmPhrase: 'fills', onConfirm: action.run })} />);
    const field = screen.getByRole('textbox');

    await user.type(field, 'fills{Enter}');
    await user.type(field, '{Enter}');

    expect(action.run).toHaveBeenCalledTimes(1);
  });
});
