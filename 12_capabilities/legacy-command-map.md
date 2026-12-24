---
id: NF-LEGACY
type: reference
title: Legacy command coverage map
description: Every NeuroForge v0.4.1 CLI command and its v2 home, so no capability disappears silently.
tags: [compatibility, commands, coverage]
---
# Legacy command map

`runtime` means the thin deterministic runtime returns evidence directly. `hybrid` means the runtime writes state/routes and the model executes the named playbook. `playbook` means the model performs the work using the named map/reference; the CLI accepts the legacy command and returns its route card instead of pretending to automate judgment.

| Legacy command | v2 status | v2 home / behavior |
|---|---|---|
| `mcp` | runtime | `12_capabilities/mcp-tools.md`; 14 legacy-compatible stdio JSON-RPC tools plus 4 native tools |
| `version` | runtime | prints `2.0.0-beta.1` |
| `init` | runtime | creates `.neuroforge/` and `.neurocode` from templates |
| `status` | runtime | scan summary + project state + memory count |
| `analyze` | runtime | deterministic index, stack, routes, models, tests |
| `impact` | runtime | reverse dependency, routes/tests blast radius |
| `product` | runtime | matches product domains and requirements from `09_product/` |
| `plan` | runtime | mode + route cards + blueprint + requirements + gate INCOMPLETE |
| `report` | runtime | read-only report plan and findings |
| `debug` | runtime | debug mode plan with root-cause playbook |
| `inspect` | runtime | read-only inspection mission record + evidence summary |
| `repair` | hybrid | creates bounded `.neuroforge/missions/` record; execute `07_debugging/CONTEXT.md` + verify |
| `improve` | hybrid | creates full-engineering mission record; execute `03_planning` -> `06_verification` |
| `resume` | runtime | re-analyzes project and returns latest mission state; never replays stale actions |
| `mission-status` | runtime | reads saved mission state and live task/evidence data |
| `maturity` | runtime | honest recognition/parser/runner levels from observed files and manifests |
| `verify` | runtime | runs checks, evaluates Quality Gate, saves evidence |
| `review` | runtime | read-only review of git diff with risk checklist |
| `security` | runtime | static secret/pattern scan, labeled findings |
| `loadtest` | playbook | `11_operations/contracts.md` with explicit target approval |
| `deps` | runtime | local dependency inventory; online advisory not required |
| `contract` | playbook | `11_operations/contracts.md` OpenAPI/contract checks |
| `capacity` | playbook | `11_operations/capacity-cost.md` arithmetic with assumptions |
| `deploy-review` | playbook | `11_operations/deployment.md` readiness checklist |
| `deploy-strategy` | playbook | `11_operations/deployment.md` topology choice |
| `runbook` | playbook | `11_operations/runbook.md` + `_templates/runbook.md` |
| `cost` | playbook | `11_operations/capacity-cost.md`; user-supplied date/currency only |
| `benchmark` | playbook | `07_debugging/repair-loop.md` + `06_verification/evidence.md`; compare against baseline |
| `sources` | runtime | `08_knowledge/sources.md` list |
| `ui-audit` | playbook | `06_verification/browser-audit.md` with a real browser tool |
| `ui-repair` | hybrid | `05_implementation/playbooks/frontend.md` + browser before/after evidence |
| `business-analyze` | runtime | domain requirement matching from `09_product/` |
| `generate-business-tests` | playbook | `05_implementation/playbooks/testing.md` + domain pack risks |
| `test-quality` | playbook | `05_implementation/playbooks/testing.md`; weak-test review |
| `mutation` | playbook | `06_verification/test-strategy.md` on an isolated copy |
| `performance-audit` | playbook | `06_verification/performance.md`; measure first |
| `security-audit` | hybrid | `06_verification/security-review.md` + runtime security scan |
| `health` | runtime | `02_project_intelligence/health.md` dimensions from scan |
| `infra-assess` | playbook | `11_operations/deployment.md` + `capacity-cost.md` |
| `delivery-plan` | playbook | `11_operations/CONTEXT.md` discovery-to-release plan; release approval gate |
| `benchmark-engineering` | runtime | deterministic fixture-based check of v2 gate honesty |
| `self-guard` | runtime | flags protected paths `.neuroforge`, `00_identity`, `12_capabilities` |
| `benchmark-ai-first` | runtime | deterministic scripted baseline comparison |
| `assist` | runtime | `12_capabilities/assistance.md` contract object |
| `memory` | runtime | search/add/list `.neuroforge/memory/` Markdown |
| `tech` | runtime | curated technology recommendation record from `03_planning/tech-selection.md` |
| `research` | runtime | reads local `.neuroforge/research/` radar notes; no implicit network |
| `llm` | playbook | `03_planning/tech-selection.md` + host/model configuration; never invents keys |
| `eval` | playbook | `06_verification/test-strategy.md` + `evidence.md` |
| `harness` | playbook | `03_planning/CONTEXT.md` + `_templates/blueprint.md` |
| `capabilities` | runtime | prints this matrix / `capability_matrix.xlsx` summary |
| `agents` | runtime | role catalogue from `12_capabilities/role-contracts.md` |

## New v2 commands

`route <request>`, `context <request>`, `map [--id ID]`, `guide <legacy-command>` expose the file-first steering layer directly.
