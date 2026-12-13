#!/usr/bin/env bash
# One-shot deploy into the CURRENT OpenShift project.
#   export GIT_URL=https://github.com/<you>/<repo>.git
#   export OPENAI_API_KEY=sk-...
#   ./scripts/deploy.sh
set -euo pipefail
: "${GIT_URL:?Set GIT_URL, e.g. https://github.com/you/rag-openshift.git}"
: "${OPENAI_API_KEY:?Set OPENAI_API_KEY}"
export GIT_REF="${GIT_REF:-main}"
export GIT_URL

cd "$(dirname "$0")/.."

# substitute ${GIT_URL} / ${GIT_REF} in a manifest (no envsubst dependency)
render() { sed -e "s|\${GIT_URL}|${GIT_URL}|g" -e "s|\${GIT_REF}|${GIT_REF}|g" "$1"; }
echo "==> Using project: $(oc project -q)"

echo "==> Secrets + ConfigMap"
./scripts/create-secrets.sh
oc apply -f openshift/01-configmap.yaml

echo "==> Build pgvector-enabled Postgres image"
render openshift/02-postgres-build.yaml | oc apply -f -
oc start-build postgres-pgvector --follow --wait

echo "==> Deploy Postgres (PVC + Deployment + Service)"
oc apply -f openshift/03-postgres.yaml
oc rollout status deployment/postgres --timeout=300s
./scripts/init-db.sh

echo "==> S2I build of the FastAPI app"
render openshift/04-api-build.yaml | oc apply -f -
oc start-build rag-api --follow --wait

echo "==> Deploy API + TLS Route"
oc apply -f openshift/05-api.yaml
oc apply -f openshift/06-route.yaml
oc rollout status deployment/rag-api --timeout=300s

HOST=$(oc get route rag-api -o jsonpath='{.spec.host}')
echo
echo "Done:  https://${HOST}/docs"
echo "API key: $(oc get secret rag-secrets -o jsonpath='{.data.API_KEY}' | base64 -d)"
echo "Smoke test:  ./scripts/smoke-test.sh"
