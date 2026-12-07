############################################################
#  [*] Auth tests — the login, the session wall, the brake
#
#  Through the real routes and middleware, against the
#  throwaway database of runTests.sh: login (ok, wrong
#  password and unknown account answering alike, malformed
#  bodies, wrong methods, the 5-failure brake and its
#  window, the audit rows — a login linked to its account,
#  a failure to none), logout flushing the server-side
#  session, auth/me, LoginRequiredMiddleware's 401 for
#  every anonymous API call and what it lets through
#  (health, auth/*, non-API paths), a deactivated account
#  locked out at once, and the ensure_admin command that
#  provisions the account.
#
#  Hashing runs under MD5 (support.fast_hashing) — except
#  ProductionHasherTests, which logs in once with the real
#  PBKDF2 hash ensure_admin writes.
############################################################


import json
import os
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.contrib.sessions.models import Session
from django.core.management import CommandError, call_command
from django.test import Client, TestCase
from django.utils import timezone

from analytics.tests.test_api import quiet_request_log, spec_schemas, spec_text
from ops.auth import FAILURE_WINDOW, MAX_FAILURES, SESSION_KEY
from ops.models import AuditLog, JobConfig, JobRun, SystemUser
from ops.tests.support import ADMIN_EMAIL, ADMIN_PASSWORD, fast_hashing, log_in, make_admin

LOGIN = "/django/api/auth/login"
LOGOUT = "/django/api/auth/logout"
ME = "/django/api/auth/me"
HEALTH = "/django/api/health"
MARKETS = "/django/api/markets"
OVERVIEW = "/django/api/control/overview"
RECONCILE = "/django/api/control/reconcile"

NOT_LOGGED_IN = {"error": "not logged in"}
WRONG_CREDENTIALS = {"error": "wrong email or password"}








############################################################
# AuthTestCase
############################################################
#
# One administrator per class (self.admin, MD5-hashed) and
# an ANONYMOUS client — these tests log in through the
# route itself.
#
# Used by:
#   - LoginTests, SessionTests, MiddlewareTests (below)
############################################################

@fast_hashing
class AuthTestCase(TestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.enterClassContext(quiet_request_log())


    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()






    ############################################################
    # post
    ############################################################
    #
    # POSTs a JSON body — or `raw` text exactly as given, for
    # the malformed ones — from self.client or `client`, and
    # returns the response unchecked.
    #
    # Used by:
    #   - login (below), every test that posts
    ############################################################

    def post(self, path, body=None, raw=None, client=None):
        data = raw if raw is not None else json.dumps({} if body is None else body)
        return (client or self.client).post(path, data=data, content_type="application/json")






    ############################################################
    # login
    ############################################################
    #
    # The login route with these credentials — the class
    # admin's by default.
    #
    # Used by:
    #   - LoginTests, SessionTests (below)
    ############################################################

    def login(self, email=ADMIN_EMAIL, password=ADMIN_PASSWORD, client=None):
        return self.post(LOGIN, {"email": email, "password": password}, client=client)






    ############################################################
    # assertMatchesSchema
    ############################################################
    #
    # The object's keys are exactly the named swagger
    # component schema's properties.
    #
    # Used by:
    #   - LoginTests, SessionTests (below) — Me, LoggedOut
    ############################################################

    def assertMatchesSchema(self, obj, name):
        self.assertEqual(set(obj), spec_schemas(spec_text())[name], name)








############################################################
# LoginTests
############################################################

class LoginTests(AuthTestCase):

    def test_login_starts_a_fresh_server_side_session(self):
        # A session from before the login (fixation) must not
        # be the one that gets the identity
        before = self.client.session
        before["seen"] = True
        before.save()

        response = self.login()
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), {"email": ADMIN_EMAIL, "admin": True})
        self.assertMatchesSchema(response.json(), "Me")

        cookie = response.cookies[settings.SESSION_COOKIE_NAME]
        self.assertNotEqual(cookie.value, before.session_key)
        self.assertFalse(Session.objects.filter(session_key=before.session_key).exists())
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Strict")
        # A browser-session cookie: no expiry of its own
        self.assertEqual((cookie["expires"], cookie["max-age"]), ("", ""))

        session = Session.objects.get(session_key=cookie.value)
        self.assertEqual(session.get_decoded()[SESSION_KEY], ADMIN_EMAIL)
        self.assertLessEqual(session.expire_date, timezone.now() + timedelta(hours=12))

        self.admin.refresh_from_db()
        self.assertIsNotNone(self.admin.last_login)
        self.assertEqual(list(AuditLog.objects.values_list("user", "user_account", "action", "ok")),
                         [(ADMIN_EMAIL, self.admin.pk, "login", True)])
        self.assertEqual(self.client.get(ME).json(), {"email": ADMIN_EMAIL, "admin": True})


    def test_email_is_trimmed_and_case_insensitive(self):
        response = self.login(email="  QA@Polyscanner.TEST ")
        self.assertEqual((response.status_code, response.json()["email"]), (200, ADMIN_EMAIL))


    def test_wrong_password_and_unknown_account_answer_alike(self):
        with mock.patch("ops.api.auth_views.make_password", wraps=make_password) as hashed:
            wrong = self.login(password="not the password")
            # The real account: check_password does the hashing
            hashed.assert_not_called()
            unknown = self.login(email="nobody@polyscanner.test", password="not the password")
            # An unknown account is hashed too — same work, same time
            hashed.assert_called_once_with("not the password")

        self.assertEqual((wrong.status_code, wrong.json()), (401, WRONG_CREDENTIALS))
        self.assertEqual((unknown.status_code, unknown.json()), (401, WRONG_CREDENTIALS))
        self.assertNotIn(settings.SESSION_COOKIE_NAME, wrong.cookies)
        self.assertEqual(self.client.get(ME).status_code, 401)
        # A failure links no account — not even the one whose
        # address was typed
        self.assertEqual(
            list(AuditLog.objects.order_by("id").values_list("user", "user_account", "action", "ok", "detail")),
            [(ADMIN_EMAIL, None, "login_failed", False, "wrong password"),
             ("nobody@polyscanner.test", None, "login_failed", False, "unknown account")],
        )


    def test_malformed_bodies_are_400_and_not_counted(self):
        cases = [
            ("", "email and password are required"),
            ("{}", "email and password are required"),
            ("not json", "body must be JSON"),
            ("[1, 2]", "body must be JSON"),
            ("null", "body must be JSON"),
            ('"qa@polyscanner.test"', "body must be JSON"),
            (json.dumps({"email": ADMIN_EMAIL}), "email and password are required"),
            (json.dumps({"email": "   ", "password": ADMIN_PASSWORD}), "email and password are required"),
            (json.dumps({"email": ADMIN_EMAIL, "password": ""}), "email and password are required"),
            # A JSON null used to become the account "none"
            (json.dumps({"email": None, "password": ADMIN_PASSWORD}), "must be strings"),
            (json.dumps({"email": ADMIN_EMAIL, "password": 12345}), "must be strings"),
            (json.dumps({"email": [ADMIN_EMAIL], "password": ADMIN_PASSWORD}), "must be strings"),
            # Its failure row used to overflow AuditLog.user (a 500)
            (json.dumps({"email": "q" * 250 + "@polyscanner.test", "password": "guess"}), "email is too long"),
        ]
        for raw, fragment in cases:
            with self.subTest(body=raw):
                response = self.post(LOGIN, raw=raw)
                self.assertEqual(response.status_code, 400)
                self.assertIn(fragment, response.json()["error"])
        self.assertFalse(AuditLog.objects.exists())


    def test_wrong_methods_are_405_with_allow(self):
        for method, path, allow in [("get", LOGIN, "POST"), ("put", LOGIN, "POST"), ("get", LOGOUT, "POST"),
                                    ("post", ME, "GET"), ("delete", ME, "GET")]:
            with self.subTest(method=method, path=path):
                response = getattr(self.client, method)(path)
                self.assertEqual((response.status_code, response["Allow"]), (405, allow))
                self.assertIn("not allowed", response.json()["error"])


    def test_five_failures_throttle_the_account(self):
        for attempt in range(MAX_FAILURES):
            self.assertEqual(self.login(password=f"wrong {attempt}").status_code, 401)

        # Refused before the password is checked: the right one
        # does not get in, and the refusal is not a failure
        refused = self.login()
        self.assertEqual(refused.status_code, 429)
        self.assertIn("too many failed attempts", refused.json()["error"])
        self.assertEqual(AuditLog.objects.filter(action="login_failed").count(), MAX_FAILURES)
        self.assertFalse(AuditLog.objects.filter(action="login").exists())
        self.assertEqual(self.client.get(ME).status_code, 401)

        # Per account: another one still logs in
        make_admin(email="other@polyscanner.test")
        self.assertEqual(self.login(email="other@polyscanner.test").status_code, 200)


    def test_the_brake_does_not_tell_accounts_apart(self):
        for _attempt in range(MAX_FAILURES):
            self.login(email="nobody@polyscanner.test", password="guess")
        response = self.login(email="nobody@polyscanner.test", password="guess")
        self.assertEqual(response.status_code, 429)


    def test_the_brake_lifts_after_the_window(self):
        for _attempt in range(MAX_FAILURES - 1):
            self.login(password="wrong")
        # One below the limit: the right password still works
        self.assertEqual(self.login(client=Client()).status_code, 200)
        self.login(password="wrong")
        self.assertEqual(self.login().status_code, 429)

        AuditLog.objects.filter(action="login_failed").update(at=timezone.now() - FAILURE_WINDOW - timedelta(seconds=1))
        self.assertEqual(self.login().status_code, 200)








############################################################
# SessionTests
############################################################

class SessionTests(AuthTestCase):

    def test_logout_flushes_the_server_side_session(self):
        self.assertEqual(self.login().status_code, 200)
        key = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        self.assertEqual(self.client.get(ME).status_code, 200)

        response = self.post(LOGOUT)
        self.assertEqual((response.status_code, response.json()), (200, {"ok": True}))
        self.assertMatchesSchema(response.json(), "LoggedOut")
        self.assertFalse(Session.objects.filter(session_key=key).exists())
        self.assertEqual(self.client.get(ME).status_code, 401)

        # The old cookie, replayed, points at nothing
        replay = Client()
        replay.cookies[settings.SESSION_COOKIE_NAME] = key
        self.assertEqual(replay.get(ME).json(), NOT_LOGGED_IN)
        self.assertEqual(replay.get(OVERVIEW).status_code, 401)
        self.assertEqual(list(AuditLog.objects.filter(action="logout").values_list("user", "user_account")),
                         [(ADMIN_EMAIL, self.admin.pk)])


    def test_logout_without_a_session_is_harmless(self):
        response = self.post(LOGOUT)
        self.assertEqual((response.status_code, response.json()), (200, {"ok": True}))
        self.assertFalse(AuditLog.objects.exists())


    def test_me(self):
        response = self.client.get(ME)
        self.assertEqual((response.status_code, response.json()), (401, NOT_LOGGED_IN))
        log_in(self.client, self.admin)
        response = self.client.get(ME)
        self.assertEqual((response.status_code, response.json()), (200, {"email": ADMIN_EMAIL, "admin": True}))


    def test_a_deactivated_account_is_locked_out_at_once(self):
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(self.client.get(MARKETS).status_code, 200)

        SystemUser.objects.filter(pk=self.admin.pk).update(is_active=False)
        for path in (ME, MARKETS, OVERVIEW):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).json(), NOT_LOGGED_IN)
        self.assertEqual(self.post(RECONCILE).status_code, 401)
        self.assertFalse(JobRun.objects.exists())

        # ... and cannot log in again — told apart from nothing
        again = self.login()
        self.assertEqual((again.status_code, again.json()), (401, WRONG_CREDENTIALS))


    def test_a_session_for_no_account_is_401(self):
        session = self.client.session
        session[SESSION_KEY] = "deleted@polyscanner.test"
        session.save()
        self.assertEqual(self.client.get(MARKETS).json(), NOT_LOGGED_IN)
        forged = Client()
        forged.cookies[settings.SESSION_COOKIE_NAME] = "x" * 32
        self.assertEqual(forged.get(MARKETS).json(), NOT_LOGGED_IN)








############################################################
# MiddlewareTests
############################################################

class MiddlewareTests(AuthTestCase):

    def test_anonymous_api_calls_are_401_before_the_view(self):
        calls = [
            ("get", MARKETS), ("post", MARKETS), ("get", OVERVIEW), ("get", "/django/api/control/jobs/runs/1"),
            ("post", RECONCILE), ("post", "/django/api/control/jobs/housekeeping"),
            ("post", "/django/api/control/streams/fills/pause"), ("get", "/django/api/does/not/exist"),
            # health is public as that exact path only
            ("get", "/django/api/healthz"), ("get", "/django/api/health/x"), ("get", "/django/api/health/"),
        ]
        for method, path in calls:
            with self.subTest(method=method, path=path):
                response = self.post(path, {"enabled": True}) if method == "post" else self.client.get(path)
                self.assertEqual((response.status_code, response.json()), (401, NOT_LOGGED_IN))
        # Before the view means no side effect: no run, no switch
        # touched, no audit row
        self.assertFalse(JobRun.objects.exists())
        self.assertFalse(JobConfig.objects.exclude(updated_by="").exists())
        self.assertFalse(AuditLog.objects.exists())


    def test_health_stays_public(self):
        response = self.client.get(HEALTH)
        self.assertEqual(response.status_code, 200)
        self.assertIn(response.json()["status"], ("ok", "degraded"))


    def test_auth_routes_reach_their_views(self):
        self.assertEqual(self.post(LOGIN).json(), {"error": "email and password are required"})
        self.assertEqual(self.post(LOGOUT).status_code, 200)
        self.assertEqual(self.client.get(ME).status_code, 401)


    def test_paths_outside_the_api_pass_through(self):
        for path in ("/", "/django/admin", "/api/markets"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual((response.status_code, response.json()), (404, {"error": "not found"}))








############################################################
# EnsureAdminTests
############################################################
#
# The provisioning command: the account in .env always
# works after it ran (created, password reset, reactivated)
# and the run is idempotent.
############################################################

@fast_hashing
class EnsureAdminTests(TestCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.enterClassContext(quiet_request_log())


    def ensure(self, email="Ops@Polyscanner.Test ", password="a long enough password"):
        out = StringIO()
        env = {"POLYSCANNER_ADMIN_EMAIL": email, "POLYSCANNER_ADMIN_PASSWORD": password}
        with mock.patch.dict(os.environ, env):
            call_command("ensure_admin", stdout=out)
        return out.getvalue().strip()


    def can_log_in(self, password):
        response = Client().post(LOGIN, {"email": "ops@polyscanner.test", "password": password},
                                 content_type="application/json")
        return response.status_code == 200


    def test_create_update_reactivate_and_idempotence(self):
        self.assertEqual(self.ensure(), "admin ops@polyscanner.test created")
        self.assertTrue(self.can_log_in("a long enough password"))
        self.assertEqual(self.ensure(), "admin ops@polyscanner.test up to date")

        # A password change ends the account's live sessions (the
        # login above left one): a leaked cookie dies with the
        # old password
        self.assertEqual(self.ensure(password="another long password"),
                         "admin ops@polyscanner.test updated, 1 session(s) ended")
        self.assertFalse(self.can_log_in("a long enough password"))
        self.assertTrue(self.can_log_in("another long password"))

        SystemUser.objects.update(is_active=False)
        self.assertEqual(self.ensure(password="another long password"),
                         "admin ops@polyscanner.test updated, 1 session(s) ended")
        self.assertTrue(SystemUser.objects.get().is_active)
        self.assertEqual(SystemUser.objects.count(), 1)


    def test_refuses_a_missing_email_or_a_short_password(self):
        for email, password in [("", "a long enough password"), ("ops@polyscanner.test", "short")]:
            with self.subTest(email=email, password=password), self.assertRaises(CommandError):
                self.ensure(email=email, password=password)
        self.assertFalse(SystemUser.objects.exists())








############################################################
# ProductionHasherTests
############################################################
#
# The one login with Django's real default hasher (PBKDF2,
# seconds per hash on a busy host): what ensure_admin writes
# in production verifies without django.contrib.auth
# installed.
############################################################

class ProductionHasherTests(TestCase):

    def test_ensure_admin_hash_logs_in(self):
        env = {"POLYSCANNER_ADMIN_EMAIL": "ops@polyscanner.test", "POLYSCANNER_ADMIN_PASSWORD": "a long enough password"}
        with mock.patch.dict(os.environ, env):
            call_command("ensure_admin", stdout=StringIO())
        self.assertTrue(SystemUser.objects.get().password.startswith("pbkdf2_sha256$"))
        response = self.client.post(LOGIN, {"email": "ops@polyscanner.test", "password": "a long enough password"},
                                    content_type="application/json")
        self.assertEqual(response.status_code, 200, response.content)
