############################################################
#  [*] Session authentication — who may use the API
#
#  The session (Django's DB-backed sessions) holds only the
#  administrator's email; the account is re-read on every
#  request, so deactivating it locks the user out at once
#  and no stale identity survives inside a cookie.
#
#    login / logout / current_user — the session helpers
#    is_public                     — health and auth/*, the
#                                    only session-free paths
#    LoginRequiredMiddleware       — every /django/api/*
#                                    route answers 401 without
#                                    a valid session, except
#                                    the is_public ones
#    throttled / record_failure    — per-account brute-force
#                                    brake on login
#
#  No CSRF middleware (house pattern): the Caddy endpoint
#  refuses cross-origin requests, the session cookie is
#  SameSite=Strict and HttpOnly, and every state-changing
#  route is POST with a JSON body.
############################################################


from datetime import timedelta

from django.http import JsonResponse
from django.utils import timezone

from .models import AuditLog, SystemUser

SESSION_KEY = "polyscanner_user"

# Reachable without a session: the uptime probe (this exact
# path — as a prefix it would make any future
# /django/api/health… route public by accident) and the
# login flow itself
PUBLIC_PATHS = ("/django/api/health",)
PUBLIC_PREFIXES = ("/django/api/auth/",)

# The login brake: this many failures for one account within
# the window refuse further attempts until it passes
MAX_FAILURES = 5
FAILURE_WINDOW = timedelta(minutes=15)








############################################################
# login / logout / current_user
############################################################
#
# Used by:
#   - ops/api/auth_views.py, LoginRequiredMiddleware (below)
############################################################

def login(request, user):
    request.session.cycle_key()
    request.session[SESSION_KEY] = user.email
    SystemUser.objects.filter(pk=user.pk).update(last_login=timezone.now())


def logout(request):
    request.session.flush()


def current_user(request):
    email = request.session.get(SESSION_KEY)
    if not email:
        return None
    return SystemUser.objects.filter(email=email, is_active=True).first()








############################################################
# throttled / record_failure
############################################################
#
# Failed logins are audit rows, so the brake survives
# restarts and works across every web worker. Throttling by
# account (not by IP): the ingress forwards client-supplied
# X-Forwarded-For, which an attacker controls. A failure
# row holds the address that was typed and links no
# account — nobody logged in, whoever owns that address.
#
# Used by:
#   - ops/api/auth_views.login_view
############################################################

def throttled(email):
    since = timezone.now() - FAILURE_WINDOW
    return AuditLog.objects.filter(action="login_failed", user=email, at__gte=since).count() >= MAX_FAILURES


def record_failure(email, reason):
    AuditLog.objects.create(user=email, action="login_failed", ok=False, detail=reason)








############################################################
# is_public
############################################################
#
# The paths LoginRequiredMiddleware lets through without a
# session: /django/api/health exactly, and everything under
# /django/api/auth/ (login, logout, me — me answers its own
# 401).
#
# Used by:
#   - LoginRequiredMiddleware (below)
############################################################

def is_public(path):
    return path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES)








############################################################
# LoginRequiredMiddleware
############################################################
#
# Runs after SessionMiddleware. Sets request.current_user
# for authenticated API calls; everything outside
# /django/api/ (nothing else is routed here) passes through.
#
# Used by:
#   - settings.MIDDLEWARE
############################################################

class LoginRequiredMiddleware:

    def __init__(self, get_response):
        self.get_response = get_response


    def __call__(self, request):
        path = request.path_info
        if path.startswith("/django/api/") and not is_public(path):
            user = current_user(request)
            if user is None:
                return JsonResponse({"error": "not logged in"}, status=401)
            request.current_user = user
        return self.get_response(request)
