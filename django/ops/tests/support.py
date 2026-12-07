############################################################
#  [*] Test support — administrator accounts and sessions
#
#  What every test of a login-walled route needs: an ops
#  SystemUser with a real password hash, and a test client
#  that carries its session (the email under
#  ops.auth.SESSION_KEY, exactly what a login stores). The
#  login flow itself is tested through the API in
#  ops/tests/test_auth.py.
############################################################


from functools import cache

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.test import override_settings

from ops.auth import SESSION_KEY
from ops.models import SystemUser

ADMIN_EMAIL = "qa@polyscanner.test"
ADMIN_PASSWORD = "correct horse battery staple"

# Django's PBKDF2 default costs seconds per hash on a busy
# host, and a login hashes on every attempt — test classes
# that log in over and over run under MD5 instead (Django's
# own advice for test suites)
fast_hashing = override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])








############################################################
# make_admin
############################################################
#
# An administrator account (active unless `fields` says
# otherwise), its password hashed by _hash.
#
# Used by:
#   - analytics/tests/test_api.py — ApiTestCase,
#     MaterializedCandlesTests
#   - ops/tests/test_auth.py, test_control.py
############################################################

def make_admin(email=ADMIN_EMAIL, password=ADMIN_PASSWORD, **fields):
    return SystemUser.objects.create(email=email, password=_hash(password, tuple(settings.PASSWORD_HASHERS)), **fields)








############################################################
# _hash
############################################################
#
# make_password, computed once per password under each
# PASSWORD_HASHERS setting (the `hashers` key) and then
# reused: a fresh PBKDF2 run for every test class would
# cost the suite minutes, and a hash cached under another
# setting would not verify.
#
# Used by:
#   - make_admin (above)
############################################################

@cache
def _hash(password, hashers):
    return make_password(password)








############################################################
# log_in
############################################################
#
# Gives the test client `user`'s session without going
# through the login route (and its password check):
# client.session creates and saves a session and sets its
# cookie, then the email goes in the way ops.auth.login
# puts it.
#
# Used by:
#   - analytics/tests/test_api.py — ApiTestCase,
#     MaterializedCandlesTests
#   - ops/tests/test_auth.py, test_control.py
############################################################

def log_in(client, user):
    session = client.session
    session[SESSION_KEY] = user.email
    session.save()
