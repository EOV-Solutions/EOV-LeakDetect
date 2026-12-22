#!/bin/bash
# Runs once when the Postgres volume is created: roles, then migrations in order.
set -euo pipefail
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<SQL
CREATE ROLE ai_writer LOGIN PASSWORD '${AI_WRITER_PASSWORD}';
CREATE ROLE be_reader LOGIN PASSWORD '${BE_READER_PASSWORD}';
GRANT CONNECT ON DATABASE ${POSTGRES_DB} TO ai_writer, be_reader;
GRANT CREATE ON DATABASE ${POSTGRES_DB} TO ai_writer;
SQL
for f in /migrations/*.sql; do
  echo "apply $f"; psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f "$f"
done
