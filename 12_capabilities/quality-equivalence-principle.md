---
title: QEP — Quality Equivalence Principle
description: Workload-invariant engineering quality — a task gets the same appropriate quality contract, acceptance criteria and verification depth whether it is the only task or one of a thousand. Cross-cutting policy, not a domain.
tags: [qep, quality, workload-invariance, batching, completion-integrity, drift, handoff, multi-agent]
---

# QEP · Quality Equivalence Principle (Workload-Invariant Engineering Quality)

## The principle
> هر تسک را طوری انجام بده که انگار تنها تسک موجود در پروژه است. تعداد تسک‌ها، حجم پروژه، فشار برای اتمام یا طولانی شدن فرایند، هرگز بهانه‌ای برای کاهش کیفیت استدلال، پیاده‌سازی یا اعتبارسنجی نیست. اگر نمی‌توانی همه کارها را با استاندارد لازم انجام دهی، دامنه اجرا را مدیریت کن؛ کیفیت را قربانی نکن.

> Treat every task as if it were the only task in the project. Workload size, project volume, pressure to finish or long-running processes are never an excuse to reduce reasoning, implementation or verification quality. If capacity is insufficient, manage execution scope — never silently sacrifice quality.

QEP is a **cross-cutting engineering policy and enforcement layer**, not a new domain folder or route. It applies to every plan, every implementation, every verification and every report.

## What is workload-invariant (and what may change with workload)
| Workload may change | Workload must NEVER change |
|---|---|
| Task order, execution batches, concurrency (within safe limits), waiting queue, completion time | The task's quality contract: required quality dimensions, verification depth, acceptance criteria, security/regression expectations, reporting requirements |
| How many tasks run per batch (with capacity + conflict rules) | Whether a task is `IMPLEMENTED` vs `VERIFIED`; evidence requirements; honesty about partial/blocked work |
| Pausing when capacity < 1 or dependencies/conflicts are unresolved | Scope of a task without explicit, visible owner approval |

**Appropriate depth is decided by task type, risk, complexity, acceptance and files — never by workload size, task position, remaining context, deadline, or available capacity.** A trivial text fix keeps a lightweight contract (no unnecessary ceremony); a payment/auth/migration/security task always gets deep design, verification and regression checks — even if it is task 999 of 1000.

## Runtime API (module `src/neuroforge/qep.py`, CLI `neuroforge qep`, MCP tool `qep`)
| Action | Purpose |
|---|---|
| `principle` | The principle, completion states and meanings |
| `contract --task TEXT [--acceptance JSON] [--files JSON] [--risk] [--complexity] [--type]` | Per-task quality contract + `contract_fingerprint` (same task ⇒ same contract regardless of workload) |
| `delegate --task TEXT --agent A [--role R] [--files JSON]` | Delegation contract: same quality standard, explicit scope, report format, shared-resource conflict duty |
| `plan --tasks JSON [--capacity N]` | Plan any number of tasks: per-task contracts, dependency levels, conflict-free batches, exclusive high-risk batches, blocked cycles, capacity pause — no task lost |
| `start --tasks JSON [--capacity N]` | Persist execution ledger `.neuroforge/qep/execution.json` |
| `update --task-id ID --state S [--evidence ...] [--checks JSON] [--note ...] [--blockers JSON]` | Evidence-based state transition (rules below) |
| `status` | Ledger summary: verified vs unverified/partial/blocked, all_tasks_verified |
| `drift [--signals JSON] [--update-baseline]` | Deterministic drift indicators (no invented score) |
| `handoff [--objective ...] [--decisions JSON] ...` | Save `.neuroforge/qep/handoff.json/.md` across context transitions |
| `resume` | Reconstruct context from handoff + actual file fingerprints; downgrade stale/missing-evidence claims; list `reverify_required` |
| `review --outputs JSON [--no-apply]` | Multi-agent integration review: rejects claims without evidence/checks, failed checks, unmet dependencies, duplicate task claims, file conflicts |
| `report` | Combined execution + drift + handoff status |

## Quality contract dimensions
`understanding`, `investigation`, `engineering_design`, `implementation`, `verification`, `regression`, `reporting`. Each included dimension has a depth (`targeted` / `standard` / `deep`) and concrete checks; dimensions that are not materially relevant are listed in `not_applicable` with a reason (e.g. architecture review for a low-risk docs edit). High-impact contracts add security/data-integrity checks and `high_impact_approval_required: true`. Each contract carries default acceptance criteria by task type (feature/fix/test/docs/research/refactor/config) unless the owner supplies acceptance criteria, plus `verification.cannot_claim_verified_without` and `completion_rules`.

## Completion integrity (execution ledger)
States: `NOT_STARTED → INVESTIGATING → PLANNED → IMPLEMENTING → IMPLEMENTED → VERIFYING → VERIFIED`, plus `BLOCKED`, `PARTIALLY_COMPLETED`, `FAILED`.
- **IMPLEMENTED ≠ VERIFIED.** `VERIFIED` requires: recorded evidence (actual test/check/runtime observation), at least one passing check entry in `checks` (no `false` values), and every dependency already `VERIFIED`.
- Failed verification checks (a `false` value) are rejected as `verification_checks_failed`: failure evidence is recorded and the task stays/becomes `PARTIALLY_COMPLETED` — never `VERIFIED`.
- `IMPLEMENTED` on a dependent task is rejected while an upstream dependency is not `VERIFIED` (no premature downstream completion).
- `BLOCKED` / `PARTIALLY_COMPLETED` require a reason (`note` or `blockers`); blocked reasons and recovery path remain visible.
- Status reports counts (`verified`, `unverified_or_partial`, `blocked`, `not_started`, `all_tasks_verified`) — never a percentage pretending attempts are completion.

## Workload planning rules
- Contracts, fingerprints, acceptance criteria and verification depths are identical whether the task is alone or inside a 100-task/1000-task plan (tested).
- Dependencies are ordered by level; unknown deps are reported in `dependency_errors`; cycles block the affected tasks (`BLOCKED`, reason `dependency_cycle`) and their dependents instead of losing or silently completing them.
- Tasks sharing files/resources never run in the same batch; high-risk tasks get exclusive single-task batches.
- `capacity` bounds batch size; `capacity < 1` pauses safely (`paused: true`, reason `capacity_unavailable`) while preserving every task and contract. Capacity never reduces verification depth.
- 1000-task plans stay linear-ish and keep every task's identity (`id`, `source_index`, `batch`, `contract_id`).

## Quality drift detection
`detect_drift(signals, baseline)` evaluates measurable indicators only (no arbitrary score): false completion claims (critical), unresolved/ignored test failures (high), skipped tests (medium/high if >20% of suite, ≥3, or growing), placeholder/TODO growth vs baseline, unresolved assumptions growth, missing acceptance criteria, unverified integrations, repeated shortcuts, repeated component edits without verification, incomplete reports. Level: `none` / `watch` / `degraded` / `critical`; `drift_detected` for degraded/critical. Output lists indicators with values/thresholds, affected tasks, cause hints and recovery actions: stop/adjust the affected flow, reassess the contract, restore missing investigation/verification, report honestly. Limitations are explicit: indicators detect measurable drift, not reasoning quality directly.

## Context preservation (handoff/resume)
`handoff` stores objective, decisions, discoveries, open questions, blockers, evidence, per-task acceptance criteria/contracts/evidence, pending integration work, handoff instructions, and fingerprints (sha256 + size + existence) of tracked/files-touched files. `resume` reloads it, compares current file fingerprints and: marks previous `VERIFIED` tasks as `reverify_required` (claims are not proof), downgrades verified tasks with missing evidence to `PARTIALLY_COMPLETED` (`evidence_missing_on_resume`), downgrades verified tasks whose files changed to `VERIFYING` (`files_changed_after_handoff`), flags `IMPLEMENTED/VERIFYING` tasks whose files changed, and persists downgrades into the execution ledger. Unfinished tasks keep their acceptance criteria and states.

## Multi-agent consistency
`delegation_contract` gives each agent the same workload-invariant quality contract, scope, obligations and report format. `review_agent_outputs` normalizes project-relative changed-file paths, rejects absolute paths and parent traversal, checks each reported file against the task's declared `files` scope (directory scopes end in `/`; glob patterns are supported), requires non-empty `changed_files` for IMPLEMENTED/VERIFIED scoped claims, and detects separator/case aliases as conflicts. It also rejects: VERIFIED without evidence, VERIFIED without acceptance checks, failed checks, unmet dependencies, unresolved file conflicts, duplicate claims for the same task. These checks validate agent-reported paths, not the actual Git diff; the integrating agent must still compare the report with the repository diff. File conflicts are detected within each submitted review batch, so submit all concurrent agents' outputs together. This is a structural review only: it does not execute agent-reported checks. Therefore an agent's `VERIFIED` claim is applied only as `IMPLEMENTED`, its check booleans are not persisted as passing verification results, and the task is listed in `verification_pending` until an independent verification step records actual evidence. Conflicting/duplicate tasks are never auto-applied; accepted outputs can be applied to the ledger via `update_task` (which re-enforces state rules). The integrating agent must inspect actual diffs, run combined tests and resolve conflicts; delegation never transfers quality responsibility.

## Integration
- **Planner**: every plan now carries `blueprint.quality_contract` (the task's workload-invariant contract), a `qep` advice block (principle, rules, completion states, contract preview), a QEP risk line and a QEP acceptance criterion — `advanced_capabilities.quality_equivalence_principle`.
- **PESM / AEAF / DSI / ERE / verification**: QEP is the cross-cutting invariant over them — PESM precision, AEAF alternative exploration, DSI evidence and ERE release safety all keep the task's contract depth independent of workload; the Quality Gate still requires real PASS evidence.
- **Studio Beta**: surfaces QEP status/contracts and requires evidence for VERIFIED; shows the task contract with the plan.
- **Not a domain**: no new domain folder/route; keeps MAP.md at 24 routes / 23 domain folders.

## Implemented vs planned (honest)
- Implemented & tested: contract generation/classification, workload planning (deps, cycles, conflicts, capacity, 1000 tasks), execution ledger with evidence-based transitions, drift detection with baseline delta, handoff/resume with fingerprint-based downgrades, delegation contract + multi-agent integration review, planner integration, CLI + MCP, docs.
- Not implemented: automatic interception of an external LLM's tool calls (QEP provides enforceable contracts/ledgers/tools that the host AI and Studio must use; it cannot force an uncooperative external agent to call them), automatic execution of test commands inside `update` (evidence is caller-supplied, not auto-collected; direct `update` is an attestation channel, not independent proof), semantic reasoning-quality scoring (explicitly out of scope — only measurable indicators).
