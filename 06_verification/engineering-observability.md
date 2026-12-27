# Engineering Observability & Evaluation (Capability A)
Distinguishes task completion from verified success using an append-only evidence ledger: `.neuroforge/obs/ledger.jsonl`.

## Events
- `verify.result` — trusted runner evidence is emitted only by `neuroforge verify run` after checks execute. `observe verify` / MCP `observe.verify` can record an external assertion, but it is tagged `external_assertion` and never counts as trusted execution evidence.
- `decision` — decision + assumptions + evidence references.
- `attempt` — task, approach, family, outcome (failed/success), evidence.
- `claim` — task, claim text, evidence refs, claimed_verified; recorded only through the dedicated claim API.
- `record` — arbitrary non-reserved kind/data (secrets redacted). Generic recording cannot create `verify.result` or `claim` events.

## Evaluation
`neuroforge observe evaluate [--run-id ID] --json` maps the latest (or selected) verify evidence to dimensions: functional correctness (tests), security implications (static scan), scope integrity (PESM audit), lint quality, runtime smoke (URL), product readiness (PEIG). Result classification:
- `VERIFIED` — gate PASS and every required check ran and passed.
- `PARTIALLY_VERIFIED` — some required checks passed but evidence is incomplete.
- `FAILED` — gate FAIL or a required check failed.
- `UNVERIFIED` — no trusted `verify.run` evidence recorded. External assertions and legacy events without trusted runner provenance are visible but do not establish verification. Self-reported success is never proof.
Limitations are always attached; no invented scores.

## Failure analysis & replay
`observe patterns` deterministically counts: repeated failed checks, recurring regression areas, repeated unsuccessful approach families (≥2 failures), excessive retries (≥3 fails without success), false completion claims (verified claim without an exact reference to an earlier trusted PASS verify event or its evidence file), PESM scope failures, incomplete verification runs.
`observe replay [--run-id ID]` reconstructs an ordered evidence timeline (decisions, attempts, claims, verify results), labeling external assertions separately from runner-produced results. `deterministic_replay: false`: external services/models are nondeterministic; only recorded evidence/decisions are reconstructed.
MCP tool `observe`; planner `advanced_capabilities.observability`. Ledger entries are redacted before write.
