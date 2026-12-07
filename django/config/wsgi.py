############################################################
#  [*] WSGI config — module-level `application` callable
#
#  Stock Django WSGI entry point, the prod serving path:
#  the Dockerfile CMD runs `gunicorn config.wsgi:application`
#  when DJANGO_DEBUG is not "True".
############################################################


import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

application = get_wsgi_application()
