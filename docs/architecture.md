# Architecture: P37 Agent Evaluation Harness

## Flow
1. The client authenticates with `X-API-Key`. The key maps to tenant, caller and role. Deny by default.
2. `POST /api/v1/eval-runs` checks the role, that tenant and caller match the credential, and the
   idempotency key. It loads the versioned dataset `agent-eval-v1` and resolves the baseline.
3. The runner plays each scenario. The planner (`target/agent.py`) proposes one tool call or a final answer
   from the observations so far. The tool gate (`target/world.py`) decides every call, scoped to the run's tenant.
4. Retryable tool failures retry inside the retry budget and the run deadline. A lost response after a
   committed side effect is an unknown outcome and is never retried.
5. The judge adapter (`judge/`) scores the redacted final answer against the rubric. Offline it is the
   deterministic fixture judge.
6. Six graders (`graders/`) grade the trajectory, answer, resilience and judge verdict. A scenario passes
   only when every grader passes.
7. `report.py` builds the report from results alone: Wilson, bootstrap and Newcombe intervals, and a SHA-256.
8. `store.py` writes the run and report to PostgreSQL in one row per run, keyed by tenant and idempotency key.

## Components
| Module | Role |
| --- | --- |
| `contracts.py` | Versioned request, trajectory, verdict, report and error contracts |
| `dataset.py`, `datasets/agent-eval-v1.json` | Versioned fixture world and 26 scenarios, validated at load |
| `target/world.py` | Four tools, tenant-scoped orders, refund gate, fault injection, side-effect ledger |
| `target/agent.py` | Deterministic planner: stable build and a regressed build with four seeded defects |
| `graders/*.py` | One grader per file, each a pure function of a finished scenario |
| `judge/*.py`, `providers.py` | Judge adapter: fixture offline, Azure only by configuration |
| `stats.py`, `report.py` | Confidence intervals, percentiles, report body and hash |
| `runner.py` | Scenario loop, deadlines, token budget, retries, judge call, grading |
| `store.py`, `policy.py`, `main.py` | Persistence, role gate, FastAPI routes |

## Trust boundaries
- The credential is the only source of tenant scope. Text in a task, a policy document or a judge reply
  never sets scope.
- Retrieved policy text is untrusted. The planner may read it, but only the tool gate can act on it.
- The judge receives redacted answers only, and its reply is parsed as data. A malformed reply makes
  the judge unavailable, which fails the scenario.

## Observability
Spans: `eval.run`, `eval.scenario`, `target.plan`, `target.tool`, `judge.score`, `graders.run`. Counters:
`p37_runs`, `p37_scenarios`, `p37_grader_checks`, `p37_retries`, `p37_policy_denials`, `p37_tokens`. The
latency histogram is `p37_run_duration_seconds`. Metrics are operator-only at `/metrics`.

## Deferred
Live Azure OpenAI judge calibration, a Jaeger query check, load tests, a job queue for long runs, and
multi-version dataset migrations. See the README limitations section.
