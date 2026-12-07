############################################################
#  [*] ensure_admin — create or update the GUI administrator
#
#    manage.py ensure_admin
#
#  Reads POLYSCANNER_ADMIN_EMAIL and POLYSCANNER_ADMIN_PASSWORD
#  from the environment (runUpdateThisStack.sh generates the
#  password into .env on first run) and makes that account
#  exist, active, with that password — so the credentials in
#  .env are always the working ones. Changing the password
#  also ends every session of that account (a leaked cookie
#  dies with the old password). Idempotent.
############################################################


import os

from django.contrib.auth.hashers import check_password, make_password
from django.core.management.base import BaseCommand, CommandError

from django.contrib.sessions.models import Session

from ops.auth import SESSION_KEY
from ops.models import SystemUser








############################################################
# Command
############################################################

class Command(BaseCommand):
    help = "Create/update the admin account from POLYSCANNER_ADMIN_EMAIL / _PASSWORD"


    def handle(self, *args, **opts):
        email = os.environ.get("POLYSCANNER_ADMIN_EMAIL", "").strip().lower()
        password = os.environ.get("POLYSCANNER_ADMIN_PASSWORD", "")
        if not email or len(password) < 12:
            raise CommandError("POLYSCANNER_ADMIN_EMAIL and a POLYSCANNER_ADMIN_PASSWORD of 12+ characters are required")

        user = SystemUser.objects.filter(email=email).first()
        if user is None:
            SystemUser.objects.create(email=email, password=make_password(password))
            self.stdout.write(f"admin {email} created")
        elif not check_password(password, user.password) or not user.is_active:
            user.password = make_password(password)
            user.is_active = True
            user.save(update_fields=["password", "is_active"])
            ended = 0
            for session in Session.objects.all():
                if session.get_decoded().get(SESSION_KEY) == email:
                    session.delete()
                    ended += 1
            self.stdout.write(f"admin {email} updated, {ended} session(s) ended")
        else:
            self.stdout.write(f"admin {email} up to date")
