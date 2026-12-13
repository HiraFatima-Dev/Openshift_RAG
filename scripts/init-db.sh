#!/usr/bin/env bash
# Enables the pgvector extension (needs the Postgres admin user). Idempotent.
set -euo pipefail
POD=$(oc get pod -l app=postgres --field-selector=status.phase=Running \
      -o jsonpath='{.items[0].metadata.name}')
echo "==> Enabling pgvector in pod $POD"
oc exec "$POD" -- bash -c '
  PGPASSWORD="$POSTGRESQL_ADMIN_PASSWORD" psql -h 127.0.0.1 -U postgres \
    -d "$POSTGRESQL_DATABASE" -c "CREATE EXTENSION IF NOT EXISTS vector;" \
    -c "\dx vector"'
