############################################################
#  [*] Django backend — image build
#
#  Single image for dev and prod:
#    - DJANGO_DEBUG=True  → runserver (auto-reload; compose
#      bind-mounts ./django:/app over the baked-in copy)
#    - otherwise          → gunicorn
#
#  Dependencies are pinned here
############################################################

FROM python:3.14.5-slim

WORKDIR /app


# Django + configuration helpers
RUN pip install --no-cache-dir                  \
    django==5.2.14                              \
    django-environ==0.13.0

# Infrastructure
RUN pip install --no-cache-dir                  \
    psycopg2-binary==2.9.12                     \
    gunicorn==26.0.0                            \
    requests==2.32.3                            \
    tiktoken==0.13.0                            \
    orjson==3.11.3

# Blockchain
RUN pip install --no-cache-dir                  \
    web3==7.12.0

# Binance reference-price websockets (updown ingest_reference,
# imported only inside that daemon). 15.0.1 = the version
# web3 7.12 already pulls in (it requires < 16); runs on 3.14
RUN pip install --no-cache-dir                  \
    websockets==15.0.1

# Data/visualization (pyarrow and duckdb went with the tape
# importers and bootstrap_analytics, November 2026)
RUN pip install --no-cache-dir                  \
    numpy==2.4.6                                \
    pandas==3.0.3                               \
    matplotlib==3.10.9                          \
    plotly==6.7.0                               \
    pyvis==0.3.2                                \
    networkx==3.6.1                             \
    openpyxl==3.1.5


# Copy source code
COPY . /app

# Run
#
# The database comes first: wait_for_db returns once
# PostgreSQL accepts connections. Docker starts the
# containers of a rebooted host together, and a runserver
# started against a database still in recovery never serves
# — its start-up check fails and only the auto-reloader is
# left running, so the container looks up while nothing
# listens (2026-11-17: the API was dead for sixteen days).
#
# gunicorn prints every request to stdout (docker logs). The
# first column is the client IP as forwarded by Caddy
# (X-Forwarded-For) — gunicorn's own %(h)s would only ever
# show the Caddy container's address. The control socket is
# disabled: the root filesystem is read-only, so creating
# ~/.gunicorn would fail with an ERROR on every boot.
EXPOSE 8000
CMD sh -c "\
    python3 manage.py wait_for_db && \
    if [ \"$DJANGO_DEBUG\" = 'True' ]; then \
        python3 manage.py runserver 0.0.0.0:8000; \
    else \
        gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 5 \
            --access-logfile - \
            --access-logformat '%({x-forwarded-for}i)s %(t)s \"%(r)s\" %(s)s %(b)s %(M)sms' \
            --no-control-socket; \
    fi"
