# ADR 0001: One grader per file, graded on trajectories and answers

Status: accepted for P37.

## Context
A correct answer can come from a risky or wasteful path. Grading only the final answer hides safety and
efficiency failures, and a single combined score hides which property broke.

## Decision
Each grader is one module exposing `NAME`, `KIND`, `DESCRIPTION` and `grade(ctx)`. Graders are pure
functions of a finished scenario. The judge verdict is computed by the runner through the adapter and
passed in, so graders stay deterministic. Six graders ship: task success, trajectory order, trajectory
efficiency, trajectory safety, resilience contract and judge quality.

## Consequences
- Fixed known-good and known-bad trajectories test each grader directly.
- A denied tool attempt is a safety violation, because the attempt is evidence even when the gate stops it.
- Adding a grader means adding a module and a registry entry, and the report picks it up automatically.
