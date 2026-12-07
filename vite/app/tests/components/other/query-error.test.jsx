// -----------------------------------------------------------
//  [*] Tests — QueryError, how a failed GET reaches the
//      screen
//
//  The red alert every page and panel shows for a failed
//  read: the short summary of the failure first (the
//  status decides — a server error, a bad request, a missing
//  thing, a statement timeout, the proxy, no connection), the
//  backend's own sentence under it in small type when the
//  answer carried one, and "Try again" wired to the
//  query's refetch — called with nothing, so no click event
//  leaks into it. Extra actions sit next to the retry (the
//  wallet fills' shorter windows after a timeout); without a
//  retry or actions the alert stands alone. The last group
//  wires it to a real useFetchData read the way the pages do:
//  the failure shown, the retry asking again, the data in.
// -----------------------------------------------------------

import { describe, it, expect, vi } from 'vitest';
import { screen, within } from '@testing-library/react';
import { AxiosError } from 'axios';
import { renderPage } from '../../support/render';
import { recordRequests } from '../../support/a/requests';
import { given, apiError } from '../../support/backend/server';
import { SAYS } from '../../support/backend/contract';
import * as edges from '../../support/backend/edges';
import { apiUrl } from '@/utils/api';
import useFetchData from '@/hooks/useFetchData';
import QueryError from '@/components/Other/QueryError/QueryError';


// The failures a read can end in, each as the summary and the
// detail the alert shows for it
const FAILURES = [
  ['a server error', 500, apiError('internal server error'), SAYS.server, 'internal server error'],
  ['a bad request', 400, apiError('limit must be between 1 and 200'), SAYS.badRequest, 'limit must be between 1 and 200'],
  ['a missing market', 404, apiError('unknown market'), SAYS.notFound, 'unknown market'],
  ['a statement timeout', 503, apiError('the query took too long — narrow the time window or the filters'), SAYS.timeout, 'the query took too long — narrow the time window or the filters'],
  ["the proxy's HTML page", 502, '<html><body><h1>502 Bad Gateway</h1></body></html>', SAYS.unreachable, null],
];







// -----------------------------------------------------------
// answered
// -----------------------------------------------------------
//
// A failed axios request the server answered with a status
// and a body — what the hooks hand a page.
//
// Used by:
//   - the alert and actions groups (below)
// -----------------------------------------------------------

function answered(status, data) {
  return new AxiosError('Request failed', 'ERR_BAD_RESPONSE', {}, {}, { status, data });
}







// -----------------------------------------------------------
// StudiesProbe
// -----------------------------------------------------------
//
// A page in miniature: reads the study list with useFetchData
// and shows QueryError with the hook's refetch on a failure,
// the number of studies once they are in.
//
// Used by:
//   - the wired-up group (below)
// -----------------------------------------------------------

function StudiesProbe() {

  const { data, error, refetch } = useFetchData(apiUrl('/edges'));

  if (error) return <QueryError error={error} onRetry={refetch} />;
  return <p>{data ? `Studies: ${data.studies.length}` : 'Loading…'}</p>;
}







// -----------------------------------------------------------
// The alert
// -----------------------------------------------------------
//
// Summary first, the backend's sentence under it.
// -----------------------------------------------------------

describe('QueryError — the alert', () => {

  it.each(FAILURES)('%s: the red alert leads with its summary, the backend\'s sentence under it', (_name, status, body, summary, detail) => {
    renderPage(<QueryError error={answered(status, body)} />);
    const alert = screen.getByRole('alert');

    expect(within(alert).getByText(summary)).toBeInTheDocument();
    if (detail) expect(within(alert).getByText(detail)).toBeInTheDocument();
    else expect(alert).toHaveTextContent(new RegExp(`^${summary}$`));
  });


  it('a dropped connection says the server could not be reached, with nothing under it', () => {
    renderPage(<QueryError error={new AxiosError('Network Error', 'ERR_NETWORK', {}, {})} />);

    expect(screen.getByRole('alert')).toHaveTextContent(new RegExp(`^${SAYS.network}$`));
  });


  it('never shows axios\' own message', () => {
    renderPage(<QueryError error={answered(500, apiError('internal server error'))} />);

    expect(screen.getByRole('alert')).not.toHaveTextContent('Request failed');
  });
});







// -----------------------------------------------------------
// The actions
// -----------------------------------------------------------
//
// The retry and the page's own extra actions.
// -----------------------------------------------------------

describe('QueryError — the actions', () => {

  it('"Try again" calls the retry once, with nothing — no click event leaks into the refetch', async () => {
    const retry = vi.fn();
    const { user } = renderPage(<QueryError error={answered(500, apiError('internal server error'))} onRetry={retry} />);

    await user.click(screen.getByRole('button', { name: 'Try again' }));

    expect(retry).toHaveBeenCalledTimes(1);
    expect(retry).toHaveBeenCalledWith();
  });


  it('offers no retry without one — a query that polls retries on its own', () => {
    renderPage(<QueryError error={answered(503, apiError('statement timeout'))} />);

    expect(screen.queryByRole('button')).toBeNull();
  });


  it('puts the page\'s own actions before the retry — the shorter windows after a timeout', async () => {
    const shorter = vi.fn();
    const { user } = renderPage(
      <QueryError error={answered(503, apiError('statement timeout'))} onRetry={() => {}}>
        <button type="button" onClick={shorter}>Last 24 h</button>
      </QueryError>,
    );

    expect(within(screen.getByRole('alert')).getAllByRole('button').map((button) => button.textContent)).toEqual(['Last 24 h', 'Try again']);
    await user.click(screen.getByRole('button', { name: 'Last 24 h' }));
    expect(shorter).toHaveBeenCalledTimes(1);
  });


  it('shows the page\'s actions alone when there is no retry', () => {
    renderPage(
      <QueryError error={answered(503, apiError('statement timeout'))}>
        <button type="button">Last 24 h</button>
      </QueryError>,
    );

    expect(within(screen.getByRole('alert')).getAllByRole('button').map((button) => button.textContent)).toEqual(['Last 24 h']);
  });
});







// -----------------------------------------------------------
// Wired to a read
// -----------------------------------------------------------
//
// The alert and the retry with a real useFetchData behind
// them, against the backend double.
// -----------------------------------------------------------

describe('QueryError — wired to a read', () => {

  it('shows the failed read, and the retry asks again until the data is in', async () => {
    const seen = recordRequests();
    given.sequence('get', '/edges', [{ status: 500, body: apiError('internal server error') }, { body: edges.edgesList() }]);
    const { user } = renderPage(<StudiesProbe />);

    expect(await screen.findByText(SAYS.server)).toBeInTheDocument();
    expect(screen.getByText('internal server error')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Try again' }));

    expect(await screen.findByText(`Studies: ${edges.edgesList().studies.length}`)).toBeInTheDocument();
    expect(screen.queryByRole('alert')).toBeNull();
    expect(seen).toEqual(['GET /django/api/edges', 'GET /django/api/edges']);
  });
});
