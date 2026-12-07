// -----------------------------------------------------------
//  [*] Navbar — WalletSearch
//
//  The top-bar search box: paste a wallet address and press
//  Enter to open its profile. A pasted market condition id
//  (0x + 64 hex) opens that market instead — the two id
//  shapes cannot be confused, and "I have an id from
//  somewhere" is the common case for both. Input is trimmed
//  and lowercased (checksummed addresses carry capitals).
//
//  Anything else turns the box red with a tooltip naming the
//  accepted shapes, until the text changes; meanwhile the
//  field is marked invalid and described by that hint, so
//  assistive technology learns of the rejection too. The
//  field rests as a grey well in the white bar and turns
//  white with a burgundy ring while focused.
//
//  Used by:
//    - Navbar — on every signed-in page
// -----------------------------------------------------------

import { useId, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import Tooltip from '@mui/material/Tooltip';
import SearchRoundedIcon from '@mui/icons-material/SearchRounded';
import CloseRoundedIcon from '@mui/icons-material/CloseRounded';
import { isAddress, isConditionId, normalizeHex } from '@/utils/api';







// -----------------------------------------------------------
// WalletSearch (default export)
// -----------------------------------------------------------
//
// A form with the search role: submit (Enter) navigates,
// the × clears. The page it opens owns everything after
// that — including "wallet not found".
//
// Used by:
//   - Navbar
// -----------------------------------------------------------

export default function WalletSearch() {

  const navigate = useNavigate();
  const [value, setValue] = useState('');
  const [invalid, setInvalid] = useState(false);

  // The hint's tooltip carries this id, so the field can
  // point at it while a rejected search keeps it open
  const hintId = useId();


  const submit = (event) => {
    event.preventDefault();
    const text = normalizeHex(value);
    if (!text) return;

    if (isAddress(text) || isConditionId(text)) {
      navigate(isAddress(text) ? `/wallets/${text}` : `/markets/${text}`);
      setValue('');
      setInvalid(false);
      return;
    }
    setInvalid(true);
  };


  return (
    <form onSubmit={submit} role="search" className="flex-1 min-w-0 max-w-[560px]">
      {/* MUI makes a string title the name of the tooltip's
          child; describeChild turns the hint into a description
          instead, and without the hover listener it puts no
          native title on the label either — this tooltip opens
          only for a rejected search. */}
      <Tooltip
        id={hintId}
        open={invalid}
        placement="bottom-start"
        title="Enter a wallet address (0x + 40 characters) or a market condition id (0x + 64 characters)"
        describeChild
        disableHoverListener
      >
        <label
          className={`group flex items-center gap-2 h-[38px] px-3 rounded-[9px] border transition-[background-color,border-color,box-shadow] cursor-text
            bg-gray-100 text-gray-900 hover:bg-gray-50 focus-within:bg-white focus-within:shadow-[0_0_0_3px_rgba(123,0,63,0.12)]
            ${invalid ? 'border-bad focus-within:border-bad' : 'border-transparent hover:border-rule focus-within:border-primary/50'}`}
        >
          <SearchRoundedIcon sx={{ fontSize: 19 }} className="shrink-0 text-gray-500" />
          <input
            value={value}
            onChange={(event) => {
              setValue(event.target.value);
              setInvalid(false);
            }}
            placeholder="Wallet address (0x…)"
            aria-label="Wallet address or market condition id"
            aria-invalid={invalid}
            aria-describedby={invalid ? hintId : undefined}
            spellCheck={false}
            autoComplete="off"
            className="flex-1 min-w-0 bg-transparent border-0 outline-none text-[14px] text-inherit placeholder:text-gray-500 group-focus-within:placeholder:text-gray-400"
          />
          {value && (
            <button
              type="button"
              aria-label="Clear"
              onClick={() => {
                setValue('');
                setInvalid(false);
              }}
              className="shrink-0 flex items-center bg-transparent border-0 p-0 cursor-pointer text-gray-500 hover:text-gray-900 rounded"
            >
              <CloseRoundedIcon sx={{ fontSize: 17 }} />
            </button>
          )}
        </label>
      </Tooltip>
    </form>
  );
}
