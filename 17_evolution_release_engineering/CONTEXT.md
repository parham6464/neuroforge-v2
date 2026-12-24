---
id: NF-18
type: map
title: Evolution & Release Engineering (ERE)
description: Keep software systems compatible while application code, API contracts, database schemas, clients and deployment environments evolve independently.
tags: [ere, evolution, release, compatibility, migration, api-versioning, rollback, deprecation, feature-flags]
---
# 17_evolution_release_engineering - systems evolve without breaking continuity

One job: decide how a change can ship over time without unnecessarily breaking existing users, clients, data, API contracts, migrations or running production services.

Core rule: **Compatibility by Design; Safe Evolution over Destructive Change.** Software is not static: application, backend, API contract, schema, mobile/web clients, integrations and deployment versions change independently. ERE is triggered by the Execution Planner when a change has evidenced compatibility or release impact, not only when the user says "backward compatibility".

## Inputs
- Working (this run): target project, change request, before/after JSON/OpenAPI contracts when available, migration files, infrastructure/deployment files, backup/restore evidence, usage measurements
- Reference (every run): [api-evolution.md](api-evolution.md)
- Reference (every run): [schema-evolution.md](schema-evolution.md)
- Reference (every run): [contract-compatibility.md](contract-compatibility.md)
- Reference (every run): [client-compatibility.md](client-compatibility.md)
- Reference (every run): [deployment-strategies.md](deployment-strategies.md)
- Reference (every run): [rollback-recovery.md](rollback-recovery.md)
- Reference (every run): [deprecation.md](deprecation.md)
- Reference (every run): [feature-lifecycle.md](feature-lifecycle.md)
- Reference when planning changes: [safe-api-change.md](playbooks/safe-api-change.md), [database-evolution.md](playbooks/database-evolution.md), [breaking-change-analysis.md](playbooks/breaking-change-analysis.md)
- Reference when releasing/recovering: [zero-downtime-release.md](playbooks/zero-downtime-release.md), [rollback-planning.md](playbooks/rollback-planning.md)
- Workbook: [release-assessment.md](workbooks/release-assessment.md), [compatibility-audit.md](workbooks/compatibility-audit.md)

Do NOT load: every playbook blindly; use the knowledge file that matches the evidenced surface. Never treat a successful migration as proof of safety, never invent client versions or infrastructure capabilities, and never turn a trivial UI copy change into an API-versioning project.

## Process
1. Inventory independent version dimensions from repository evidence: `python -m neuroforge ere inventory --project <path> --json`. Label missing dimensions `unknown` instead of guessing. Detect API routes/versioning style, serializers/schemas, migrations, mobile/web/desktop clients, external integrations and deployment topology.
2. Compare contracts when changing API JSON: `ere contracts --old-contract OLD --new-contract NEW --direction request|response --json` (JSON Schema, OpenAPI component or sample JSON). Classify breaking vs non-breaking changes by direction: remove/rename/type/enum/semantic changes, required additions, optional additions and nested fields. Generate explicit adapter mappings and a compatibility matrix. Add API versioning only when a breaking external contract truly requires it; otherwise keep the existing version.
3. Analyze schema evolution: `ere schema --project <path> --json`. Parse Django/SQL migrations statically, flag destructive/irreversible operations and lock/data-loss risk, find legacy source references, and produce Expand -> Backfill/dual-write -> Switch -> Verify -> Contract stages. Old application code must remain compatible with the expanded schema until contract phase.
4. Assess risk and choose the simplest feasible alternative: `ere plan --project <path> --request "<change>" ... --json`. Prefer compatibility adapters over duplicated business logic, Expand/Contract over direct drops, forward-fix corrective migrations over unsafe data rollback, and rollout mechanisms only when infrastructure evidence supports them. Integrate AEAF when the first approach conflicts with compatibility.
5. Produce a Release Plan with only relevant sections: change summary, version inventory, compatibility assessment, breaking change analysis, database migration plan, API evolution/adapters, deployment strategy, verification plan, rollback/recovery, deprecation plan, feature lifecycle and release gates. Keep every gate `not_verified` until real evidence exists.
6. Keep deprecation explicit and durable: `ere deprecation ...` tracks ACTIVE -> DEPRECATED -> MIGRATION_PERIOD -> RETIRED, reason, replacement, consumers, sunset date, usage evidence and removal prerequisites. Removing a legacy contract/field/feature requires zero-usage evidence, passed sunset, replacement and explicit approval; ERE never deletes it automatically.
7. Verify with real contract tests for old and new clients, a migration rehearsal on a restored production-size copy, backup restore check, rollback/forward-fix drill, regression tests and post-deploy health checks. Only fresh evidence can turn a release gate green.

## Outputs
- `python -m neuroforge ere inventory|contracts|schema|risk|plan|run|deprecation ... --json` and MCP tool `ere`
- `.neuroforge/ere/` artifacts: `VERSION_INVENTORY`, `COMPATIBILITY_MATRIX`, `BREAKING_CHANGE_ANALYSIS`, `MIGRATION_PLAN`, `RELEASE_PLAN`, `ROLLBACK_PLAN`, `DEPRECATION_PLAN`, `FEATURE_LIFECYCLE`, `RISK_ASSESSMENT`, `VERIFICATION_PLAN` (`.md` + `.json`), plus `deprecations.json` for durable lifecycle state
- Planner `ere` block and automatic `NF-18` route when evidence of API/schema/client/release/deprecation impact exists; `impact` adds an additive `evolution_impact` advisory
- Risk level LOW/MEDIUM/HIGH/CRITICAL from an explicit deterministic rubric (not a probability), alternative strategies with tradeoffs and feasibility, explicit unknowns and `source_modified: false` / `production_executed: false`

## Check
Evidence-backed compatibility analysis exists for changed contracts/migrations; breaking changes are not shipped as "compatible" without adapters/versioning; old app versions and data are considered; destructive/irreversible operations have Expand/Contract and backup/restore requirements; rollback keeps code and database recovery separate; deployment strategies are only recommended when repository infrastructure evidence supports them; no automatic production migration, deployment, rollback or legacy removal; real contract/migration/rollback/regression tests and fresh Quality Gate PASS are required before claiming release readiness.
