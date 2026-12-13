#!/usr/bin/env bash
# Creates the Secrets (never committed to Git). Idempotent: existing secrets are kept.
set -euo pipefail
: "${OPENAI_API_KEY:?Set OPENAI_API_KEY first (export OPENAI_API_KEY=sk-...)}"

rand() { openssl rand -hex 16; }

if oc get secret postgres-secret >/dev/null 2>&1; then
  echo "postgres-secret exists - keeping it"
  DB_PASSWORD=$(oc get secret postgres-secret -o jsonpath='{.data.POSTGRESQL_PASSWORD}' | base64 -d)
else
  DB_PASSWORD=$(rand)
  oc create secret generic postgres-secret \
    --from-literal=POSTGRESQL_USER=raguser \
    --from-literal=POSTGRESQL_PASSWORD="$DB_PASSWORD" \
    --from-literal=POSTGRESQL_ADMIN_PASSWORD="$(rand)" \
    --from-literal=POSTGRESQL_DATABASE=ragdb
fi

if oc get secret rag-secrets >/dev/null 2>&1; then
  echo "rag-secrets exists - keeping it (delete it to recreate)"
else
  oc create secret generic rag-secrets \
    --from-literal=DB_USER=raguser \
    --from-literal=DB_PASSWORD="$DB_PASSWORD" \
    --from-literal=OPENAI_API_KEY="$OPENAI_API_KEY" \
    --from-literal=API_KEY="$(rand)"
fi

# Optional: webhook secret for the Tekton EventListener / GitHub webhook
if ! oc get secret github-webhook-secret >/dev/null 2>&1; then
  oc create secret generic github-webhook-secret --from-literal=secretToken="$(rand)"
fi
