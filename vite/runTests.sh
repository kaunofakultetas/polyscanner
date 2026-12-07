#!/bin/sh
# -----------------------------------------------------------
#  [*] Frontend — regression test runner
#
#  Builds the builder stage of the PRODUCTION Dockerfile (the
#  same node image and npm install that produce dist/ — so the
#  build itself must pass first) and runs the vitest suite
#  inside a throwaway container — what gets tested is exactly
#  what ships, and the host needs no node. Extra arguments go
#  to vitest (a file, a folder, a test name filter, coverage).
#
#  While developing, the dev variant of polyscanner-vite
#  (Dockerfile.dev with the app bind-mounted) is quicker: run
#  vitest inside it directly, with its temp files under
#  node_modules/.tmp — tests/README.md has the command.
# -----------------------------------------------------------
set -e
cd "$(dirname "$0")"

sudo docker build --target builder -t polyscanner-vite-check .
sudo docker run --rm --name polyscanner-vite-tests --network none --memory=8g --memory-swap=8g --cpus=8 \
  polyscanner-vite-check npx vitest run --maxWorkers=8 "$@"
