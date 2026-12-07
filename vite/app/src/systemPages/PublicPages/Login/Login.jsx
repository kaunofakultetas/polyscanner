// -----------------------------------------------------------
//  [*] Public — Login page
//
//  The only page reachable without a session, in two halves
//  from `lg` up: the burgundy field of the institution on the
//  left — the Kaunas Faculty lockup and, as a watermark, the
//  Vilnius University seal — and the sign-in form on white on
//  the right (the mark, the product name, e-mail + password).
//  Narrower screens keep the form alone, under the faculty's
//  color lockup.
//
//    POST /django/api/auth/login
//
//  The body carries email and password; the answers:
//
//      200 → session cookie set; hard navigation to ?next=
//            (the page the user was sent here from) or "/"
//      400 → malformed / empty fields
//      401 → wrong e-mail or password (the API never says
//            which, nor whether the account exists)
//      429 → too many failed attempts (15-minute lock-out)
//
//  Opening /login also acts as logout (the house pattern):
//  the session is ended on mount — the sidebar's "Sign out"
//  is just a link here. A login submitted while that logout
//  is still on the wire waits for it, so the fresh session
//  can never be killed by the late logout.
//
//  Split into (root component last):
//
//    loginErrorText — status → the error line
//    BrandField     — the burgundy half with the VU artwork
//    CardHeader     — mark + product name + tagline
//    ErrorBox       — red error chip (hidden when empty)
//    SubmitButton   — the burgundy submit button
//    Login          — the page itself (default export)
// -----------------------------------------------------------

import { useState, useEffect, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import axios from 'axios';
import { TextField, CircularProgress } from '@mui/material';

import LogoMark from '@/components/Other/LogoMark/LogoMark';
import useDocumentTitle from '@/hooks/useDocumentTitle';
import { API_BASE, safeNextPath } from '@/utils/api';







// -----------------------------------------------------------
// loginErrorText
// -----------------------------------------------------------
//
// A failed login → the sentence under the fields. No
// response at all is a network problem.
//
// Used by:
//   - Login (below)
// -----------------------------------------------------------

function loginErrorText(error) {

  const status = error?.response?.status;
  if (!status) return 'Could not reach the server. Try again.';
  if (status === 401) return 'Wrong email or password.';
  if (status === 429) return 'Too many failed attempts. Try again in 15 minutes.';
  if (status === 400) return 'Enter your email and password.';
  return `Sign-in failed (HTTP ${status}). Try again.`;
}







// -----------------------------------------------------------
// BrandField
// -----------------------------------------------------------
//
// The left half from `lg` up: the faculty's white lockup at
// the top and the university seal, large and faint, sunk
// into the lower corner — the page says whose instrument
// this is before it asks for a password. Pure artwork: the
// seal is decoration, the lockup carries the name.
//
// Used by:
//   - Login (below)
// -----------------------------------------------------------

function BrandField() {
  return (
    <aside className="relative hidden lg:flex flex-col bg-primary text-white overflow-hidden px-12 py-11">
      <img src="/img/knf-white.png" alt="Vilnius University Kaunas Faculty" width={150} height={64} className="relative h-[64px] w-auto self-start" />
      <img
        src="/img/vu-seal-white.png"
        alt=""
        aria-hidden="true"
        width={560}
        height={560}
        className="absolute -right-[120px] -bottom-[140px] w-[560px] h-[560px] opacity-[0.07] pointer-events-none select-none"
      />
    </aside>
  );
}







// -----------------------------------------------------------
// CardHeader
// -----------------------------------------------------------
//
// The top of the form: the burgundy mark, the product name
// and what it is.
//
// Used by:
//   - Login (below)
// -----------------------------------------------------------

function CardHeader() {
  return (
    <div className="flex flex-col items-start">
      <LogoMark variant="brand" size={48} />
      <h1 className="m-0 mt-5 text-[30px] leading-tight font-semibold tracking-[-0.015em] text-gray-900">Polyscanner</h1>
      <p className="m-0 mt-1 text-[15px] text-gray-600">Polymarket market and trader analytics</p>
    </div>
  );
}







// -----------------------------------------------------------
// ErrorBox
// -----------------------------------------------------------
//
// The error message as a red chip; renders nothing while
// there is no error. Announced to screen readers (role
// alert).
//
// Used by:
//   - Login (below)
// -----------------------------------------------------------

function ErrorBox({ children }) {

  if (!children) {
    return null;
  }

  return (
    <div role="alert" className="mb-4 px-3.5 py-2.5 rounded-[8px] bg-bad-soft border border-bad/25 text-bad-ink text-[14px]">
      {children}
    </div>
  );
}







// -----------------------------------------------------------
// SubmitButton
// -----------------------------------------------------------
//
// The burgundy full-width submit button (house BrandButton
// look); while `loading` it turns grey with a spinner and
// stops accepting clicks.
//
// Used by:
//   - Login (below)
// -----------------------------------------------------------

function SubmitButton({ loading }) {

  if (loading) {
    return (
      <button
        type="button"
        disabled
        className="w-full h-[46px] rounded-[9px] bg-gray-400 text-white text-[15px] font-semibold border-none flex items-center justify-center gap-2.5"
      >
        <CircularProgress size={16} sx={{ color: 'white' }} />
        Signing in
      </button>
    );
  }

  return (
    <button
      type="submit"
      className="w-full h-[46px] rounded-[9px] bg-primary text-white text-[15px] font-semibold cursor-pointer border-none
        hover:bg-primary-dark active:translate-y-px transition-[background-color,transform] duration-150
        outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2"
    >
      Sign in
    </button>
  );
}







// -----------------------------------------------------------
// Login (default export)
// -----------------------------------------------------------
//
// Ends any session on mount, holds the two fields and does
// the login call; a success restarts the app with a full
// page load so AuthProvider sees the new session.
//
// Used by:
//   - App.jsx — route /login
// -----------------------------------------------------------

export default function Login() {

  useDocumentTitle('Sign in');
  const [searchParams] = useSearchParams();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [errorText, setErrorText] = useState('');
  const [loggingIn, setLoggingIn] = useState(false);

  // The mount-time logout, awaited before any login
  const logoutDone = useRef(Promise.resolve());


  // Visiting /login logs the user out — end the session on
  // the server; the answer clears the (HttpOnly) cookie
  useEffect(() => {
    logoutDone.current = axios.post(`${API_BASE}/auth/logout`, {}, { withCredentials: true }).catch(() => {});
  }, []);


  const submit = async (event) => {
    event.preventDefault();
    if (!email.trim() || !password) {
      setErrorText('Enter your email and password.');
      return;
    }

    setLoggingIn(true);
    setErrorText('');
    try {
      await logoutDone.current;
      await axios.post(`${API_BASE}/auth/login`, { email: email.trim(), password }, { withCredentials: true });
      window.location.href = safeNextPath(searchParams.get('next')) ?? '/';
    } catch (error) {
      setErrorText(loginErrorText(error));
      setLoggingIn(false);
    }
  };


  return (
    <div className="min-h-screen grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] bg-white">

      <BrandField />

      <div className="flex flex-col min-h-screen">
        <main className="flex-1 flex flex-col justify-center px-6 sm:px-12 py-12">
          <img src="/img/knf-color.png" alt="Vilnius University Kaunas Faculty" width={140} height={60} className="lg:hidden h-[52px] w-auto self-start mb-12" />

          <form onSubmit={submit} noValidate className="w-full max-w-[380px] flex flex-col">
            <CardHeader />

            <p className="m-0 mt-8 text-[14px] text-gray-500">
              Sign in with the administrator account.
            </p>

            {/* Credentials */}
            <div className="mt-4 mb-6 flex flex-col gap-4">
              <TextField
                required
                size="medium"
                type="email"
                label="Email"
                autoComplete="username"
                autoFocus
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
              <TextField
                required
                size="medium"
                type="password"
                label="Password"
                autoComplete="current-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            </div>

            <ErrorBox>{errorText}</ErrorBox>

            <SubmitButton loading={loggingIn} />
          </form>
        </main>

        {/* Footer */}
        <footer className="px-6 sm:px-12 pb-8 text-[12px] text-gray-500">
          Copyright © | All Rights Reserved | VUKnF
        </footer>
      </div>
    </div>
  );
}
