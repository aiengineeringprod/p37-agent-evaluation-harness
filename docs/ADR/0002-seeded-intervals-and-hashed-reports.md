# ADR 0002: Seeded intervals and a hashed report body

Status: accepted for P37.

## Context
Agent scores are noisy and the sample is small. A point estimate alone overstates precision. A stored
report must also be checkable: two runs with the same inputs should produce the same report.

## Decision
- Pass rates use Wilson score intervals. Mean grader scores use a seeded percentile bootstrap. A baseline
  difference uses Newcombe's hybrid interval.
- The report body contains only values derived from the inputs: no run ID, timestamp or wall-clock time.
- The report carries a SHA-256 over the canonical JSON of its body.
- Latency is simulated tool time, so it is deterministic too.

## Consequences
- Same inputs, same hash. Tests check this across two independent runs.
- A different seed changes the hash but not the pass rate, which makes the seed part of the evidence.
- Bootstrap intervals are reproducible but not a substitute for more scenarios; the wide intervals on
  26 cases are shown on purpose.
