# RAG Document Q&A Service on Red Hat OpenShift

FastAPI + PostgreSQL/pgvector RAG service, built with S2I, exposed via a TLS Route,
with CI/CD on every push to GitHub (GitHub Actions or Tekton).

```
 GitHub push ──► GitHub Actions / Tekton ──► oc start-build ──► S2I build ──► ImageStream
                                                                                  │ (image trigger)
 Client ──HTTPS──► Route (edge TLS) ──► Service ──► rag-api Deployment ◄──────────┘
                                                          │  ConfigMap + Secret (env)
                                                          ▼
                                       Service ──► postgres Deployment (pgvector) ──► PVC
```

| Resume bullet | Files |
|---|---|
| FastAPI RAG service, S2I/BuildConfig, TLS Route | `app/`, `gunicorn.conf.py`, `.s2i/environment`, `openshift/04-api-build.yaml`, `05-api.yaml`, `06-route.yaml` |
| PostgreSQL + pgvector, PVC, ConfigMaps/Secrets | `postgres/Dockerfile`, `openshift/02-postgres-build.yaml`, `03-postgres.yaml`, `01-configmap.yaml`, `scripts/create-secrets.sh` |
| CI/CD on every push | `.github/workflows/ci-cd.yml` and/or `tekton/` |

## API

| Method | Path | Notes |
|---|---|---|
| GET | `/health`, `/ready` | probes, no auth |
| POST | `/documents` | multipart upload of `.pdf`, `.txt`, `.md` |
| GET | `/documents` | list ingested documents |
| DELETE | `/documents/{id}` | |
| POST | `/query` | `{"question": "...", "top_k": 5}` |

All except the probes need the header `X-API-Key: <API_KEY>`. Interactive docs are at `/docs`.

---

## Step 0 - Prerequisites (5 min)

- OpenShift cluster + `oc` CLI (the free [Developer Sandbox](https://developers.redhat.com/developer-sandbox) works)
- `oc login ...` and you are in a project (`oc project`). On the Sandbox, use the project you were given.
- A GitHub repo containing this code (public is easiest)
- An OpenAI API key (or any OpenAI-compatible endpoint: set `OPENAI_BASE_URL`, `EMBEDDING_MODEL`, `CHAT_MODEL`, `EMBEDDING_DIM`)
- `openssl`, `sed` and `bash` on your machine (Linux/macOS/WSL/Git-Bash)

## Step 1 - Run locally first (10 min, optional but saves debugging time)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q

docker compose up -d db
export DB_HOST=localhost DB_PASSWORD=ragpass OPENAI_API_KEY=sk-...
uvicorn app.main:app --reload --port 8080
# in another terminal:
curl -F "file=@sample_docs/openshift_intro.md" localhost:8080/documents
curl -H 'Content-Type: application/json' -d '{"question":"What is S2I?"}' localhost:8080/query
```

## Step 2 - Push to GitHub

```bash
git init && git add . && git commit -m "RAG service on OpenShift"
git branch -M main
git remote add origin https://github.com/<you>/<repo>.git
git push -u origin main
```

Private repo? Create a token and a source secret, then uncomment `sourceSecret` in
`openshift/02-postgres-build.yaml` and `04-api-build.yaml`:

```bash
oc create secret generic github-token \
  --from-literal=username=<github-user> --from-literal=password=<personal-access-token> \
  --type=kubernetes.io/basic-auth
oc secrets link builder github-token
```

## Step 3 - Deploy everything (about 15 min, mostly build time)

```bash
export GIT_URL=https://github.com/<you>/<repo>.git
export OPENAI_API_KEY=sk-...
./scripts/deploy.sh
```

The script does, in order:

1. Creates `postgres-secret`, `rag-secrets`, `github-webhook-secret` (random passwords and API key) and the `rag-config` ConfigMap.
2. Builds the pgvector Postgres image in-cluster (Docker strategy).
3. Deploys Postgres with a 5Gi PVC and a Service, then runs `CREATE EXTENSION vector`.
4. S2I-builds the API from GitHub (`python:3.11-ubi9` builder).
5. Deploys the API and the edge-TLS Route. It prints the URL and API key.

Then verify:

```bash
./scripts/smoke-test.sh
oc get pods,svc,route,pvc,bc,build
```

**Prove the PVC persists data:**

```bash
oc delete pod -l app=postgres && oc rollout status deployment/postgres
curl -H "X-API-Key: $(oc get secret rag-secrets -o jsonpath='{.data.API_KEY}' | base64 -d)" \
  https://$(oc get route rag-api -o jsonpath='{.spec.host}')/documents      # still listed
```

## Step 4 - CI/CD on every push (pick one)

### Option A: GitHub Actions (`.github/workflows/ci-cd.yml`)

Runs pytest, then `oc start-build rag-api`. OpenShift builds from GitHub and the
Deployment rolls out via the image trigger.

```bash
oc create sa github-deployer
oc policy add-role-to-user edit -z github-deployer
oc apply -f - <<YAML
apiVersion: v1
kind: Secret
metadata:
  name: github-deployer-token
  annotations: {kubernetes.io/service-account.name: github-deployer}
type: kubernetes.io/service-account-token
YAML
sleep 3
oc get secret github-deployer-token -o jsonpath='{.data.token}' | base64 -d; echo
oc whoami --show-server; oc project -q
```

In GitHub go to **Settings > Secrets and variables > Actions** and add the secrets
`OPENSHIFT_SERVER`, `OPENSHIFT_TOKEN`, `OPENSHIFT_NAMESPACE`.
Then `git commit --allow-empty -m "test ci" && git push` and watch the **Actions** tab.

> If role binding is blocked on your cluster (some Sandboxes), use `oc whoami -t` as
> `OPENSHIFT_TOKEN` for the demo. It expires in about 24h.
> GitHub-hosted runners need to reach the cluster API URL, so this won't work for a private or CRC cluster.

### Option B: Tekton (OpenShift Pipelines operator required)

```bash
oc apply -f tekton/pipeline.yaml
oc apply -f tekton/triggers.yaml
oc create route edge github-listener --service=el-github-listener
oc get route github-listener -o jsonpath='https://{.spec.host}{"\n"}'          # webhook URL
oc get secret github-webhook-secret -o jsonpath='{.data.secretToken}' | base64 -d; echo   # webhook secret
```

In GitHub go to **Settings > Webhooks > Add webhook**:
payload URL = the route above, content type `application/json`, secret = the token above, event = **push**.

Manual test: edit `tekton/pipelinerun.yaml` (git-url) and run `oc create -f tekton/pipelinerun.yaml`,
then `tkn pipelinerun logs -f --last`.

If you use Tekton, set the GitHub repo **variable** `USE_TEKTON=true` so Actions skips its
deploy job (otherwise every push builds twice).

---

## Day-2 operations

```bash
oc logs -f deploy/rag-api
oc start-build rag-api --follow                       # manual rebuild
oc rollout restart deployment/rag-api                 # after editing ConfigMap/Secret
oc scale deployment/rag-api --replicas=2
oc create secret generic rag-secrets --dry-run=client -o yaml \
  --from-literal=... | oc apply -f -                  # rotate secrets
```

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Postgres image build fails on `dnf install postgresql-server-devel` | Check `oc logs build/postgres-pgvector-1`. Fallback: install the CloudNativePG operator, or use `pgvector/pgvector:pg16` with an admin-granted `anyuid` SCC. |
| Postgres CrashLoopBackOff, permission errors | You're using a stock `postgres` image under the restricted SCC. Use the sclorg-based image in `postgres/`. |
| `extension "vector" is not available` | The image didn't build with pgvector. Re-run `./scripts/init-db.sh` and check the build log. |
| rag-api pod stuck `ImagePullBackOff` at first deploy | The image trigger hasn't resolved yet. Make sure `oc get istag rag-api:latest` exists, then `oc rollout restart deployment/rag-api`. |
| Build: "python:3.11-ubi9 not found" | `oc get is python -n openshift -o jsonpath='{.status.tags[*].tag}'` and update the tag in `04-api-build.yaml`. |
| API logs "DB not ready" repeatedly | Check `oc get pods`, then the Postgres logs, and that `DB_PASSWORD` in `rag-secrets` matches `POSTGRESQL_PASSWORD`. |
| `vector dimensions mismatch` | `EMBEDDING_DIM` must match the model. The table is created once: drop `chunks` and restart the API after changing it. |
| 401 from API | Send `X-API-Key` (value from `rag-secrets`). |
| 502 from API | OpenAI error: check the key and quota in `oc logs deploy/rag-api`. |
| 504 from Route | Query exceeded the Route timeout. Raise `haproxy.router.openshift.io/timeout`. |
