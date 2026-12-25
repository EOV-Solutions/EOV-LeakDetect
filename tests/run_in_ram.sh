#!/usr/bin/env bash
# Run the tests against a throwaway Postgres held in RAM (port 55439), never the shared one.
# Usage: tests/run_in_ram.sh [logs dir]. Every test of test_lifecycle runs on its own, the other files whole, 5 at a time.
set -euo pipefail
cd "$(dirname "$0")/.."
LOGS="${1:-$(mktemp -d)}"; PY="${PYTHON:-python3}"; NAME=ldt_ram_$$
set -a; . ./.env; set +a
docker run --rm -d --name "$NAME" --tmpfs /var/lib/postgresql/data:size=2g -p 127.0.0.1:55439:5432 \
  -e POSTGRES_USER=ld_owner -e POSTGRES_PASSWORD="$AI_DB_OWNER_PASSWORD" -e POSTGRES_DB=leakdetect \
  -e AI_WRITER_PASSWORD -e BE_READER_PASSWORD -e TZ=Asia/Ho_Chi_Minh -e PGTZ=Asia/Ho_Chi_Minh \
  -v "$PWD/db/init:/docker-entrypoint-initdb.d:ro" -v "$PWD/db/migrations:/migrations:ro" \
  postgres:15-bullseye postgres -c timezone=Asia/Ho_Chi_Minh >/dev/null
trap 'docker stop "$NAME" >/dev/null' EXIT
for _ in $(seq 1 30); do docker logs "$NAME" 2>&1 | grep -q "init process complete" && break; sleep 1; done; sleep 2
export AI_DB_HOST=127.0.0.1 AI_DB_PORT=55439 PYTHONPATH=src:tests LOGS PY
{ ls tests/test_*.py | grep -v test_lifecycle; grep -oE "^def test_\w+" tests/test_lifecycle.py | sed 's#def #tests/test_lifecycle.py::#'; } |
  xargs -P 5 -I{} bash -c 't={}; n=$(basename "${t##*:}" .py); s=$SECONDS
    AI_TEST_DB="r_$(echo "$n" | md5sum | cut -c1-10)" $PY -m pytest -q "$t" > "$LOGS/$n.log" 2>&1; r=$?
    echo "$([ $r = 0 ] && echo OK || echo FAILED) $n: $(tail -1 "$LOGS/$n.log")"; exit $r'
