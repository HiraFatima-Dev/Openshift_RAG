#!/usr/bin/env bash
# End-to-end check against the deployed Route.
set -euo pipefail
cd "$(dirname "$0")/.."
HOST=$(oc get route rag-api -o jsonpath='{.spec.host}')
KEY=$(oc get secret rag-secrets -o jsonpath='{.data.API_KEY}' | base64 -d)
BASE="https://${HOST}"

echo "--- health";   curl -fsS "$BASE/health"; echo
echo "--- ready";    curl -fsS "$BASE/ready"; echo
echo "--- upload";   curl -fsS -H "X-API-Key: $KEY" -F "file=@sample_docs/openshift_intro.md" "$BASE/documents"; echo
echo "--- list";     curl -fsS -H "X-API-Key: $KEY" "$BASE/documents"; echo
echo "--- query"
curl -fsS -H "X-API-Key: $KEY" -H "Content-Type: application/json" \
  -d '{"question":"What is an S2I build and why use it?"}' "$BASE/query"; echo
