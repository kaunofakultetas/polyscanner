############################################################
#  [*] ASGI config — module-level `application` callable
#
#  Stock Django ASGI entry point. Nothing serves it at the
#  moment: the Dockerfile runs runserver (dev) or gunicorn
#  on config.wsgi (prod) — kept for when an async server
#  is wired in.
############################################################


import os

from django.core.asgi import get_asgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

application = get_asgi_application()
