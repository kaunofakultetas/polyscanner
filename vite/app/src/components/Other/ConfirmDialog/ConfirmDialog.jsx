// -----------------------------------------------------------
//  [*] Other — ConfirmDialog
//
//  The confirmation step every control action goes through.
//  The caller describes the action as a `request` object and
//  the dialog does the rest: title, what will happen, an
//  optional form (e.g. the candle-refresh dates), and for
//  the dangerous ones a TYPED confirmation — the confirm
//  button stays disabled until the phrase (the stream name,
//  the job name) is typed exactly.
//
//  The request carries the `title` (the question asked), a
//  one-line `description` under it, an optional `content`
//  body (warnings, a form), the `variant` (warning unless it
//  says danger, info or default), the button label as
//  `confirmText`, an optional `confirmPhrase` to type, and
//  `onConfirm`: an async function the dialog awaits with a
//  spinner showing, closing once it is done.
//
//  While onConfirm runs the dialog cannot be dismissed (Esc,
//  backdrop and × are ignored), so an action is never left
//  half-watched — and it cannot be started a second time:
//  the confirm button is disabled, and Enter in the phrase
//  field is ignored until the first run has finished. Enter
//  confirms exactly like the button does, closing the dialog
//  once the action is done.
//
//  Split into (root component last):
//
//    PhraseField   — the typed-confirmation input
//    ConfirmDialog — the dialog (default export)
//
//  Used by:
//    - System — the single dialog instance all its panels
//      ask through (see useControlAction)
// -----------------------------------------------------------

import { useState, useEffect, useRef } from 'react';
import { TextField } from '@mui/material';
import { UniversalModal } from '@/components/Other/UniversalModal';







// -----------------------------------------------------------
// PhraseField
// -----------------------------------------------------------
//
// "To confirm, type fills": a monospace
// input that turns green once it matches; Enter confirms
// (onSubmit — the dialog guards against a second run).
//
// Used by:
//   - ConfirmDialog (below) — when the request has a
//     confirmPhrase
// -----------------------------------------------------------

function PhraseField({ phrase, value, onChange, onSubmit }) {

  const matches = value.trim() === phrase;

  return (
    <div className="rounded-xl border border-bad/30 bg-bad-soft/60 px-4 py-3">
      <div className="text-sm text-gray-700 mb-2">
        This is an important action. To confirm, type{' '}
        <code className="font-mono font-medium text-bad-ink bg-white px-1.5 py-0.5 rounded">{phrase}</code>
      </div>
      <TextField
        autoFocus
        fullWidth
        size="small"
        value={value}
        placeholder={phrase}
        color={matches ? 'success' : 'primary'}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === 'Enter' && matches) onSubmit();
        }}
        slotProps={{ htmlInput: { spellCheck: false, autoComplete: 'off', className: 'font-mono' } }}
        sx={{ backgroundColor: 'white' }}
      />
    </div>
  );
}







// -----------------------------------------------------------
// ConfirmDialog (default export)
// -----------------------------------------------------------
//
// No `request` means closed; `onClose` clears it. A fresh
// request always starts with an empty phrase field.
//
// Used by:
//   - System
// -----------------------------------------------------------

export default function ConfirmDialog({ request, onClose }) {

  const [typed, setTyped] = useState('');
  const [busy, setBusy] = useState(false);

  // Whether onConfirm is on its way right now — a ref, not
  // the busy state: a second Enter can arrive before React has
  // re-rendered with busy, and must still see the first run
  const running = useRef(false);


  // Every new request starts clean
  useEffect(() => {
    setTyped('');
    setBusy(false);
  }, [request]);


  const phrase = request?.confirmPhrase;
  const phraseOk = !phrase || typed.trim() === phrase;


  // Runs the action once; true when it ran, false when it was
  // refused (no request, the phrase not typed, a run already
  // on its way). The confirm button's path closes the dialog
  // through UniversalModal afterwards.
  const confirm = async () => {
    if (!request || !phraseOk || running.current) return false;
    running.current = true;
    setBusy(true);
    try {
      await request.onConfirm();
    } finally {
      running.current = false;
      setBusy(false);
    }
    return true;
  };


  // Enter in the phrase field: the same run, then the same
  // close the button gets
  const submitFromField = async () => {
    if (await confirm()) onClose?.();
  };


  return (
    <UniversalModal
      open={Boolean(request)}
      onClose={busy ? undefined : onClose}
      title={request?.title}
      description={request?.description}
      variant={request?.variant ?? 'warning'}
      confirmText={request?.confirmText ?? 'Confirm'}
      onConfirm={confirm}
      confirmDisabled={!phraseOk}
      loading={busy}
      closeOnBackdropClick={!busy}
      showCloseButton={!busy}
      maxWidth={560}
      fullWidth
    >
      {(request?.content || phrase) && (
        <div className="flex flex-col gap-4">
          {request?.content}
          {phrase && <PhraseField phrase={phrase} value={typed} onChange={setTyped} onSubmit={submitFromField} />}
        </div>
      )}
    </UniversalModal>
  );
}
