// -----------------------------------------------------------
//  [*] Other — QueryError
//
//  The one way a failed GET reaches the screen: a red alert
//  with a short summary of the failure (errorText —
//  network, 400, 404, 503 "The query took too long", ...), the
//  backend's own message underneath in small type (it names
//  the exact parameter), and a "Try again" button
//  wired to the query's refetch. Without it a failure would
//  be indistinguishable from an empty result.
//
//  `children` adds extra actions next to the retry button —
//  the wallet fills offer "shorter window" shortcuts after
//  a statement timeout.
//
//  Used by:
//    - every page and panel that owns a useFetchData or
//      useKeysetFeed (see the error branches across
//      systemPages/)
// -----------------------------------------------------------

import { Alert, Button } from '@mui/material';
import { errorText, errorDetail } from '@/utils/api';







// -----------------------------------------------------------
// QueryError (default export)
// -----------------------------------------------------------
//
// `error` is the axios error the request rejected with;
// `onRetry` is normally the hook's refetch (omit it for a
// query that polls on its own and will retry anyway).
//
// Used by:
//   - see the file header
// -----------------------------------------------------------

export default function QueryError({ error, onRetry, children, sx }) {

  const detail = errorDetail(error);

  return (
    <Alert
      severity="error"
      sx={{ alignItems: 'center', borderRadius: '12px', '& .MuiAlert-message': { minWidth: 0 }, ...sx }}
      action={
        (onRetry || children) && (
          <div className="flex flex-wrap gap-2 items-center justify-end">
            {children}
            {onRetry && (
              <Button variant="contained" color="primary" size="small" onClick={() => onRetry()}>
                Try again
              </Button>
            )}
          </div>
        )
      }
    >
      <div className="font-semibold">{errorText(error)}</div>
      {detail && <div className="mt-0.5 text-xs opacity-80 break-words">{detail}</div>}
    </Alert>
  );
}
