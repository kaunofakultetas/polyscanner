#!/bin/bash
############################################################
#  [*] Run the Django regression tests
#
#  Builds the production image and runs the whole suite
#  (polyscanner/tests/, analytics/tests/, ops/tests/,
#  updown/tests/) inside
#  a throwaway --rm container, against a throwaway
#  TimescaleDB container on a private throwaway network —
#  the migrations create hypertables, so the tests need the
#  real engine, but nothing that is running is touched and
#  nothing survives the run.
#
#  Two repo files are mounted in read-only: the swagger spec
#  at /swagger (analytics/tests/test_api.py and
#  ops/tests/test_control.py check every route and every
#  response shape against it) and cron/ at /cron
#  (ops/tests/test_jobs.py checks that the committed crontab
#  is exactly what ops/jobs.py generates).
#
#    ./runTests.sh                         — everything
#    ./runTests.sh polyscanner.tests.test_decode
############################################################

set -e
cd "$(dirname "$0")"

RUN="polyscanner-test-$$"
TIMESCALE_IMAGE="timescale/timescaledb:2.30.0-pg18"

# A tag of its own per run: with one shared tag, two runs at
# once (two people, two agents) would each test whichever
# image was built last. --no-prune keeps the parent layers,
# so the next build still starts from the cached ones.
IMAGE="polyscanner-django-test:$RUN"

cleanup() {
    sudo docker rm -f -v "$RUN-db" >/dev/null 2>&1 || true
    sudo docker network rm "$RUN" >/dev/null 2>&1 || true
    sudo docker rmi --no-prune "$IMAGE" >/dev/null 2>&1 || true
}
trap cleanup EXIT

sudo docker build -q -t "$IMAGE" . >/dev/null
sudo docker network create --internal "$RUN" >/dev/null
sudo docker run -d --rm --name "$RUN-db" --network "$RUN" \
    -e POSTGRES_USER=test -e POSTGRES_PASSWORD=test -e POSTGRES_DB=test \
    "$TIMESCALE_IMAGE" -c shared_preload_libraries=timescaledb >/dev/null

# Wait for the throwaway database to accept TCP connections —
# during first-time init the image runs a temporary server on
# the unix socket only, so a socket check would pass too early
for _ in $(seq 1 120); do
    sudo docker exec "$RUN-db" pg_isready -h 127.0.0.1 -U test -q && break
    sleep 1
done

sudo docker run --rm --network "$RUN" \
    -v "$(pwd)/../swagger:/swagger:ro" \
    -v "$(pwd)/../cron:/cron:ro" \
    -e DJANGO_SECRET_KEY=test-only-secret-key \
    -e DATABASE_URL="postgres://test:test@$RUN-db:5432/test" \
    "$IMAGE" \
    python3 manage.py test ${@:-polyscanner.tests analytics.tests ops.tests updown.tests} -v 2
