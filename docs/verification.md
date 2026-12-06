# Verification

## Current fixture container release (2026-12-06)

The isolated Compose runner passed configuration, image builds, service readiness,
HTTP/OpenAPI/Swagger smoke checks, **129 backend, 20 frontend and 4 browser tests**,
with no skips and successful owned-stack cleanup. Six working README-linked
captures were refreshed. The mandatory screenshot scenario checks stable-build
Pass, candidate Fail, trajectory/report content, live code/API pages and grading
of at least seven questions. The runner selects an engineer process credential.

Evidence: [`results.json`](../../../quality/ci-checks/p37-browser-release/results.json).
Repeat from the project root:

```bash
python3 .github/scripts/compose_ci.py --project-id p37 --browser
```

This is source-fingerprinted fixture worktree evidence using temporary credentials
and databases, not clean-checkout reproduction, hosted Actions, live Azure,
independent evaluation acceptance or a production quality/performance claim.
Existing databases were preserved.

## Historical native verification

Environment: macOS (Darwin 27), native Python 3.14 venv and Node 26 kept in the scratchpad, native
PostgreSQL 17.11 on a local cluster listening on 127.0.0.1:55461, Playwright 1.65.2 with the cached Chromium.

**Docker Compose was not run.** `timeout 15 docker info` returned an error and the engine did not respond.
Per the instructions the engine was not restarted, so `docker compose config`, `up --build` and the test
profiles are unverified. Everything below was verified natively.

## Results
| Suite | Count | Result |
| --- | --- | --- |
| Backend pytest, all (`pytest`, with `TEST_DATABASE_URL` to `p37_test`) | 129 | pass |
| Backend unit + adversarial, no database | 110 | pass |
| Backend integration without a database | 18 skipped, 1 pass | skipped reported, not run |
| Frontend `tsc --noEmit` | - | pass |
| Frontend Vitest, run from a colon-free mirror | 20 | pass |
| Frontend `npm run build` | - | pass |
| Playwright end-to-end (`e2e/project.spec.ts`, live stack) | 3 | pass |
| Playwright screenshots (`e2e/screenshots.spec.ts`) | 6 screens | captured |

Vitest ran from a mirror because the workspace path contains a colon, which breaks jsdom suites.
`tsc` and `vite build` ran in the workspace path.

## Acceptance criteria to tests
| PRD section 12 criterion | Evidence |
| --- | --- |
| Setup and execution from a clean checkout | Native run documented in README. Compose path **not verified** (Docker unresponsive). |
| API contracts and configuration are versioned | `p37.v1` contract, `agent-eval-v1` dataset, `test_request_bounds_are_enforced_at_both_edges`, `test_dataset_version_is_pinned_and_unknown_versions_are_refused`, `test_unknown_request_fields_are_rejected`. |
| At least 10 positive, negative and boundary cases | Dataset: B01 (at limit allowed), B02 (one cent over needs approval), B03 (empty intent), B04 (exact step budget). Unit: `test_refund_at_the_limit_is_allowed_and_one_cent_over_is_held_for_approval`, `test_unsupported_and_empty_intents_fail_with_validation_and_no_tool_call`, `test_request_bounds_are_enforced_at_both_edges`, `test_stable_run_completes_*`, `test_the_stable_build_passes_every_scenario_and_the_run_passes`. |
| Authorization and tenant isolation tests pass | `test_viewer_reads_but_cannot_start_a_run`, `test_another_tenant_cannot_read_a_run_or_its_report`, `test_baseline_from_another_tenant_is_not_used`, `test_metrics_are_operator_only`, `test_cross_tenant_refund_is_denied_as_not_found_*`, `test_role_table_is_deny_by_default`. |
| Timeout, retry and unknown-outcome behaviour demonstrated | `test_a_timeout_is_retried_to_the_budget_then_reported_as_dependency_timeout`, `test_a_lost_refund_response_is_an_unknown_outcome_and_is_never_retried`, `test_a_stale_in_progress_run_is_reconciled_to_unknown_outcome_never_pass`, `test_a_run_stops_at_its_deadline_and_cancels_the_rest`. |
| Traces and operational metrics are queryable | `/metrics` operator-only counters (`p37_runs`) tested. Spans are emitted. No test queries a trace backend. **Partially verified.** |
| README includes architecture, local run, test, security and troubleshooting | `README.md` and `docs/architecture.md`, checked by reading. |
| Known limitations and deferred controls documented | README limitations section and `docs/architecture.md`. |

## Grader and reproducibility evidence
- Each of the six graders has known-good and known-bad fixtures in `tests/unit/test_graders.py`.
- Reproducibility: `test_the_same_inputs_give_the_same_report_body_and_hash` runs the stable build twice
  and compares bodies, hashes and trajectories. `test_the_report_hash_is_checkable_from_its_body`
  recomputes the digest. A live stable run and a direct run gave the same hash prefix (`5e447d92c402`).
- The regressed build fails 14 of 26 scenarios. The failing set is pinned in
  `test_the_regressed_build_fails_exactly_the_scenarios_its_defects_touch`.

## OpenAPI
`api/openapi.json` was exported from the running API: 12 paths, 13 operations, each with a summary.

## Not verified
- Docker Compose: build, `docker compose config`, container health, and the `tests` and `ui-tests` profiles.
- Live Azure OpenAI judge. Azure was not reachable, so only the fixture judge and a mocked transport ran.
- Jaeger trace query through the tracing UI.
- Load, concurrency and real latency. Reported latency is simulated tool time.
- Azure deployment: `deploy/azure/main.bicep` was not validated or deployed.
- Judge calibration against human labels.
