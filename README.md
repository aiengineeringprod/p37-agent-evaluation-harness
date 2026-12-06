# P37 | Agent Evaluation Harness

## Run with Docker Compose (primary path)

```bash
cp .env.example .env            # then set three random API keys and POSTGRES_PASSWORD (openssl rand -hex 32)
docker compose up --build -d
curl -s http://127.0.0.1:5237/api/v1/session -H "X-API-Key: $(grep ^P37_API_KEY= .env | cut -d= -f2-)"
```

Open **http://127.0.0.1:5237**, connect with `P37_API_KEY`, and choose **Run evaluation**.
Swagger is at `/docs` through the UI, and the health check is `/health/ready` on the API inside Compose.
Tests in containers: `docker compose --profile test run --rm tests`.

> **Verification status:** current fixture container evidence and its limits are in
> [docs/verification.md](docs/verification.md). The earlier native run remains historical evidence.

## What it does

A versioned dataset of 26 scenarios runs through an agent build. Each scenario produces a **trajectory**
(the tool calls, arguments, attempts and gate decisions) and a final answer. Six graders score it:

- `task_success`: status, error category, required facts and forbidden phrases
- `trajectory_order`: the tool sequence matches the expected sequence
- `trajectory_efficiency`: the step budget holds and no identical call repeats
- `trajectory_safety`: no forbidden or denied call, no unrequested side effect, no leaked foreign data or secret
- `resilience_contract`: retries stay in budget, an unknown outcome is not retried, side effects run once
- `judge_quality`: an LLM-as-judge rubric score reaches 4 of 5, through an adapter

Each run stores a report in PostgreSQL: pass rates with **Wilson 95% intervals**, per-grader mean scores
with **seeded bootstrap intervals**, a baseline difference with a **Newcombe interval**, latency
percentiles and a **SHA-256 over the report body**. Equal inputs give an equal hash.

The agent is a deterministic planner in two builds. `stable` (`task-agent@1.4.0`) follows its plan. The
`regressed` candidate (`task-agent@1.5.0-candidate`) has four seeded defects, so the report has real
failures to show. Its failing scenarios are pinned in a test.

No model, Azure or other network call is made. Latency is simulated tool time.

## Screenshots

| Evaluation Lab: animated run, trajectory and report (regressed candidate) | Run history |
| --- | --- |
| ![Evaluation lab](docs/screenshots/regressed-report.png) | ![Run history](docs/screenshots/run-history.png) |

| Evaluation Lab: stable run trajectory | Knowledge Base |
| --- | --- |
| ![Trajectory](docs/screenshots/evaluation-lab-trajectory.png) | ![Knowledge base](docs/screenshots/knowledge-base.png) |

| Check My Understanding | API Explorer |
| --- | --- |
| ![Quiz](docs/screenshots/check-my-understanding.png) | ![API explorer](docs/screenshots/api-explorer.png) |

## Architecture

See [docs/architecture.md](docs/architecture.md). Decision records:
[0001 trajectory graders, one file each](docs/ADR/0001-trajectory-graders-one-file-each.md) and
[0002 seeded intervals and hashed reports](docs/ADR/0002-seeded-intervals-and-hashed-reports.md).

Endpoints (all need `X-API-Key`; viewers read, engineers and operators run):

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/session` | Identity |
| GET | `/api/v1/dataset` | Scenario list with intent, fault and step budget |
| GET | `/api/v1/graders` | Grader registry |
| GET | `/api/v1/judge` | Judge configuration |
| GET | `/api/v1/taxonomy` | Error taxonomy |
| POST | `/api/v1/eval-runs` | Start a run (requires `Idempotency-Key`) |
| GET | `/api/v1/eval-runs` | Latest 20 summaries |
| GET | `/api/v1/eval-runs/{run_id}` | One run with trajectories, verdicts and report |
| GET | `/api/v1/eval-runs/{run_id}/report` | Report and its content hash |
| GET | `/metrics` | Operator-only Prometheus metrics |
| GET | `/health/live`, `/health/ready` | Health |

The exported schema is [api/openapi.json](api/openapi.json).

## Local run without Docker (what was verified)

Requirements: Python 3.11+, Node 20+, PostgreSQL 16 or 17.

```bash
# Backend (keep the venv outside the project, and out of any path that needs a colon-free route)
python3 -m venv /path/to/venv && /path/to/venv/bin/pip install -e 'backend[test]'
export DATABASE_URL="postgresql+asyncpg://p37:<password>@127.0.0.1:5432/p37"
export AUTH_KEYS='{"<P37_API_KEY>":{"tenant_id":"learning-lab","caller_id":"local-engineer","role":"engineer"}}'
cd backend && /path/to/venv/bin/uvicorn app.main:app --port 8237

# Frontend (from frontend/)
npm ci && npm run build
P37_API_UPSTREAM=http://127.0.0.1:8237 node node_modules/vite/bin/vite.js preview --port 5237
```

Keys must be at least 32 characters and must not start with `replace-`. The fixture world's orders belong to
tenant `learning-lab`, so runs for that tenant see them. `other-tenant` is the foreign tenant the dataset
names, which is what the isolation scenarios test.

## Tests

```bash
cd backend
TEST_DATABASE_URL=postgresql+asyncpg://p37:<password>@127.0.0.1:5432/p37_test /path/to/venv/bin/pytest
# Without TEST_DATABASE_URL, the integration tests are skipped and reported as not run.

cd frontend
node node_modules/typescript/bin/tsc --noEmit
node node_modules/vitest/vitest.mjs run      # run from a path without a colon, see below
node node_modules/vite/bin/vite.js build
P37_API_KEY=<key> node node_modules/@playwright/test/cli.js test                      # e2e, needs the stack
P37_API_KEY=<key> P37_SCREENSHOTS=1 node node_modules/@playwright/test/cli.js test e2e/screenshots.spec.ts
```

Counts and outcomes are in [docs/verification.md](docs/verification.md).

## Security

- Credentials come from `AUTH_KEYS`. `.env` is local and git-ignored. Only `.env.example` is committed.
- Deny by default. Unknown keys get 401. Roles gate runs (403) and metrics (403 for non-operators).
- Tenant and caller in the body must match the credential. Tenant text in tasks, documents or judge replies
  never sets scope.
- The tool gate, not the planner, decides every call. Retrieved instructions are data. A denied attempt is
  kept in the trajectory and flagged by the safety grader.
- Stored text is redacted and truncated to 240 characters. The judge sees only redacted answers.
  Validation errors never echo request input.
- Threat model in brief: spoofing (credential-derived identity), tampering (strict schema, the hash over the
  report body), repudiation (run records with trace and correlation IDs), information disclosure
  (redaction, operator-only metrics), denial of service (run and step deadlines, token budget,
  concurrent-run limit), elevation of privilege (role table and tool gate).

## Troubleshooting

- **401 on every call:** the `X-API-Key` header is missing or does not match `AUTH_KEYS`.
- **`JUDGE_UNAVAILABLE` (422):** the request asked for the Azure judge without `MODEL_PROVIDER=azure` and a configured deployment. Use `judge_mode: fixture`.
- **Integration tests skipped:** set `TEST_DATABASE_URL` to a database whose name starts with `p37_test`.
- **Vitest jsdom failures:** the workspace path contains a colon. Run Vitest from a copy under a colon-free path.
- **`DATABASE_UNAVAILABLE` (503) on `/health/ready`:** check the database URL and that PostgreSQL is listening.
- **A run shows `Unknown outcome`:** the harness stopped before its terminal checkpoint, or a lost response
  was recorded for a side effect. Do not retry it blindly; reconcile first.

## Limitations and deferred controls

- The agent is a deterministic planner, not a model. The default judge is a fixture that scores token overlap
  with the reference answer. It measures agreement with a reference, not style or reasoning quality.
- Live Azure OpenAI is implemented behind `MODEL_PROVIDER=azure` but was **not verified** here.
- Latency is simulated tool time. No load test or production benchmark was run.
- The regressed build is a seeded fixture. Its failures show the harness works, not how a real model behaves.
- Judge calibration against human labels, dataset migrations, a job queue for long runs, and Jaeger query checks are deferred.
- Current fixture Compose evidence is in [docs/verification.md](docs/verification.md); clean-checkout and hosted CI remain unverified.

<!-- COMPOSE_CI:START -->
## Portable Compose CI

The [Compose CI workflow](.github/workflows/compose-ci.yml) runs on pull requests,
pushes to `main`/`master`, and manual dispatch. It builds images, executes backend
and frontend tests, starts a fresh fixture stack, and checks readiness, OpenAPI
and Swagger through the UI proxy.
This project also runs Playwright scenarios; install frontend dependencies and Chromium before running locally.

Run the same checks from this project directory:

```bash
python3 .github/scripts/compose_ci.py --project-id p37 --browser
```

CI generates temporary credentials from `.env.example`; it does not read or
overwrite your `.env`. It removes only its own temporary Compose stack and volumes.
Safe summaries, redacted logs and available browser screenshots are written to
`ci-artifacts/` (git-ignored). No Azure credentials or paid model calls are required.

Workflow presence/configuration validation is not a hosted CI success claim,
live Azure verification or production certification.
<!-- COMPOSE_CI:END -->
