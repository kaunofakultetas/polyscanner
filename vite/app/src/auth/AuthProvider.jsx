// -----------------------------------------------------------
//  [*] AuthProvider — session state for the whole app
//
//  Checks the session once on app start:
//    GET /django/api/auth/me   (session cookie included)
//  and shares the result through React context:
//    - authData — the signed-in user's email and admin flag,
//                 or undefined when not logged in (also the
//                 initial value)
//    - loading  — true until the check finishes; lets routes
//                 wait instead of redirecting to /login early
//
//  The session is the HttpOnly polyscanner_session cookie
//  (SameSite=Strict) — JavaScript never sees it, only /me
//  can tell. Every account is an administrator today
//  (admin: true), so there is a single guard.
//
//  No polling or refresh — a new login/logout becomes visible
//  on the next full page load (login and logout both end in
//  a hard navigation), and an expired session surfaces as the
//  401 → /login redirect of the data hooks.
// -----------------------------------------------------------

import { createContext, useContext, useState, useEffect } from 'react';
import axios from 'axios';
import { API_BASE } from '@/utils/api';


// The session context; the default value is what a consumer
// outside the provider would see ("still checking")
const AuthContext = createContext({ authData: undefined, loading: true });







// -----------------------------------------------------------
// AuthProvider
// -----------------------------------------------------------
//
// Runs the one /auth/me check and provides its outcome.
//
// Used by:
//   - App.jsx — wraps the router so every route can read the
//     session via useAuth
// -----------------------------------------------------------

export function AuthProvider({ children }) {

  const [authData, setAuthData] = useState(undefined);
  const [loading, setLoading] = useState(true);


  useEffect(() => {
    axios.get(`${API_BASE}/auth/me`, { withCredentials: true })
      .then((response) => {
        setAuthData(response.data);
        setLoading(false);
      })
      .catch(() => {
        // Not logged in (or the check failed) — treated the same
        setAuthData(undefined);
        setLoading(false);
      });
  }, []);


  return (
    <AuthContext.Provider value={{ authData, loading }}>
      {children}
    </AuthContext.Provider>
  );
}







// -----------------------------------------------------------
// useAuth
// -----------------------------------------------------------
//
// The session context — authData and loading, as the file
// header describes them.
//
// Used by:
//   - App.jsx — the `secured` route guard
//   - Navbar — the signed-in email next to "Sign out"
// -----------------------------------------------------------

export function useAuth() {
  return useContext(AuthContext);
}
