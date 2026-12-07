#!/usr/bin/env python
############################################################
#  [*] manage.py — Django's command-line entry point
#
#  Standard Django management shim: pins the settings
#  module to config.settings and hands argv to Django.
#  The Dockerfile CMD runs `runserver` through this file
#  in debug; prod gunicorn loads config/wsgi.py directly
#  instead.
############################################################


import os
import sys








############################################################
# main
############################################################
#
# Sets DJANGO_SETTINGS_MODULE (config.settings) and passes
# sys.argv to Django's command dispatcher. The ImportError
# re-raise is the stock Django hint for a missing venv.
#
# Used by:
#   - the `if __name__` guard below — every
#     `python3 manage.py <cmd>` invocation
############################################################

def main():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)








if __name__ == '__main__':
    main()
