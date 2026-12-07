############################################################
#  [*] Auth endpoints — the GUI's login flow
#
#    POST /django/api/auth/login   — {email, password} → session
#    POST /django/api/auth/logout  — end the session
#    GET  /django/api/auth/me      — who is logged in (or 401)
#
#  Public by design (ops/auth.is_public). Wrong
#  credentials and throttling both answer without saying
#  whether the account exists — neither by the body nor by
#  the response time (an unknown account is hashed too).
############################################################


import json

from django.contrib.auth.hashers import check_password, make_password
from django.http import JsonResponse

from analytics.api.common import api_view
from ops.auth import current_user, login, logout, record_failure, throttled
from ops.models import AuditLog, SystemUser








############################################################
# login_view
############################################################
#
# POST /django/api/auth/login
#
# Body {"email", "password"} — two strings; the email is
# matched trimmed and lowercased. 200 {"email","admin":true}
# and a fresh session cookie; 400 on a malformed body
# (non-JSON, not an object, a missing, empty or non-string
# field, an email over 254 characters); 401 on wrong
# credentials; 429 after 5 failures for the account within
# 15 minutes (the attempt is refused before the password is
# even checked). A 400 or 429 is not counted as a failure.
# A login leaves an audit row linked to the account; a 401,
# a login_failed row with only the typed address.
#
# Used by:
#   - vite Login page
############################################################

def login_view(request):
    if request.method != "POST":
        return JsonResponse({"error": "method not allowed"}, status=405, headers={"Allow": "POST"})
    try:
        body = json.loads(request.body or b"{}")
        email, password = body.get("email", ""), body.get("password", "")
    except (ValueError, AttributeError):
        return JsonResponse({"error": "body must be JSON {email, password}"}, status=400)
    # str() would turn a JSON null into the account "none"
    if not isinstance(email, str) or not isinstance(password, str):
        return JsonResponse({"error": "email and password must be strings"}, status=400)
    email = email.strip().lower()
    if not email or not password:
        return JsonResponse({"error": "email and password are required"}, status=400)
    # No account has a longer one, and its failure row would
    # overflow AuditLog.user (varchar 254) into a 500
    if len(email) > 254:
        return JsonResponse({"error": "email is too long"}, status=400)

    if throttled(email):
        return JsonResponse({"error": "too many failed attempts — try again in 15 minutes"}, status=429)

    user = SystemUser.objects.filter(email=email, is_active=True).first()
    if user is None:
        # Hash anyway: without it an unknown account answers
        # ~a PBKDF2 run faster than a wrong password
        make_password(password)
    if user is None or not check_password(password, user.password):
        record_failure(email, "unknown account" if user is None else "wrong password")
        return JsonResponse({"error": "wrong email or password"}, status=401)

    login(request, user)
    AuditLog.objects.create(user=email, user_account=user, action="login")
    return JsonResponse({"email": user.email, "admin": True})








############################################################
# logout_view
############################################################
#
# POST /django/api/auth/logout
#
# Flushes the server-side session; the cookie then points
# at nothing.
#
# Used by:
#   - vite top bar "Atsijungti"
############################################################

def logout_view(request):
    if request.method != "POST":
        return JsonResponse({"error": "method not allowed"}, status=405, headers={"Allow": "POST"})
    user = current_user(request)
    if user:
        AuditLog.objects.create(user=user.email, user_account=user, action="logout")
    logout(request)
    return JsonResponse({"ok": True})








############################################################
# me_view
############################################################
#
# GET /django/api/auth/me
#
# 200 {"email","admin":true} for a live session, else 401 —
# the GUI's AuthProvider calls it on every page load. GET
# (and HEAD) only, like every read route (api_view: 405
# otherwise).
#
# Used by:
#   - vite AuthProvider
############################################################

@api_view
def me_view(request):
    user = current_user(request)
    if user is None:
        return JsonResponse({"error": "not logged in"}, status=401)
    return JsonResponse({"email": user.email, "admin": True})
