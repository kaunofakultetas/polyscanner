// -----------------------------------------------------------
//  [*] Tests — the test harness itself (smoke)
//
//  Proves the foundation before anything is built on it: a
//  page's relative axios requests reach the msw double and its
//  answers reach the screen, a backend failure becomes the
//  page's red QueryError alert, the real App boots at a route
//  through its own BrowserRouter and session check, a visitor
//  without a session is sent to the login page, and the guards
//  work — a request the double does not know fails the test,
//  and so does a React bug report on the console.
// -----------------------------------------------------------

import { describe, it, expect } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import axios from 'axios';
import { renderPage } from '../support/render';
import { renderApp } from '../support/app';
import { given } from '../support/backend/server';
import { allowUnhandledRequests, allowConsoleErrors } from '../support/setup';
import { expectNoCrash, expectQueryError, SAYS } from '../support/backend/contract';
import EdgesHome from '@/systemPages/AdminPages/Edges/EdgesHome/EdgesHome';







// -----------------------------------------------------------
// harness smoke
// -----------------------------------------------------------
//
// Uses the edges home — one query (the study list) and cards
// drawn from a constant table, inside the full admin layout.
// -----------------------------------------------------------

describe('harness smoke', () => {

  it('renders a page whose query reaches the backend double', async () => {
    renderPage(<EdgesHome />, { route: '/edges' });

    expect(await screen.findByText('Studies published: 5 of 5')).toBeInTheDocument();
    expectNoCrash();
  });


  it('shows the red QueryError alert when the study list fails', async () => {
    given.error('get', '/edges', 'internal server error', 500);
    renderPage(<EdgesHome />, { route: '/edges' });

    await expectQueryError({ summary: SAYS.server, detail: 'internal server error' });
  });


  it('boots the real App at a route and titles the tab', async () => {
    renderApp({ route: '/edges' });

    expect(await screen.findByText('Studies published: 5 of 5')).toBeInTheDocument();
    await waitFor(() => expect(document.title).toBe('Edges · Polyscanner'));
  });


  it('sends a visitor without a session to the login page, remembering where they were going', async () => {
    given.unauthorized('get', '/auth/me');
    renderApp({ route: '/markets' });

    await waitFor(() => expect(window.location.pathname).toBe('/login'));
    expect(window.location.search).toBe('?next=%2Fmarkets');
  });


  it('records a request no handler answers (the test declares it expects one)', async () => {
    allowUnhandledRequests();
    await expect(axios.get('/django/api/no-such-endpoint')).rejects.toThrow();
  });


  it('lets a test declare a console error it provokes on purpose', () => {
    allowConsoleErrors(/unique "key" prop/);
    console.error('Each child in a list should have a unique "key" prop.');
  });
});
