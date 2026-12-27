---
id: NF-MCP
type: reference
title: MCP tools
description: The 34 tools exposed by neuroforge mcp over JSON-RPC stdio (14 legacy-compatible tools plus native DSI, PESM, AEAF, PXI, ERE, PEIG, graph and git + the seven advanced capabilities).
tags: [mcp, tools]
---
# MCP stdio tools

`neuroforge mcp --project <path>` speaks newline-delimited JSON-RPC 2.0 (`initialize`, `tools/list`, `tools/call`). The original 14 tool names and shapes remain compatible; v2-native tools extend them (`dsi`, `pesm`, `aeaf`, `pxi`, `ere`, `peig`, `csae`, `cei`, `gvei`, `gpci`, `qep`, `graph`, `git`, `observe`, `trust`, `twin`, `knowledge`, `repro`, `arch`, `econ`):

| Tool | Backing |
|---|---|
| `plan` | thin planner + Markdown route cards + PESM change map, DSI advisory and AEAF state-aware guidance |
| `analyze` | deterministic project scan |
| `impact` | dependency/route/test impact |
| `verify` | real commands + Quality Gate evidence (optional `pesm_baseline` adds required `scope_audit`) |
| `inspect` | read-only inspection report |
| `repair` | bounded bug-fix mission record (model executes playbook) |
| `improve` | full-engineering mission record (model executes playbook) |
| `resume` | re-inspect project and return saved mission |
| `mission_status` | read `.neuroforge/missions/` state |
| `maturity` | honest lexical/parser and test-runner readiness |
| `memory_search` | search `.neuroforge/memory/` |
| `record_decision` | write an ADR into project memory |
| `tech_recommend` | curated layer/product heuristic matrix |
| `research_latest` | read saved research notes under `.neuroforge/research/` |
| `dsi` | Deep Source Intelligence static analysis, feature catalog, mapping and transfer plan (no source execution) |
| `pesm` | Precision Engineering scope, baseline and audit |
| `aeaf` | Adaptive Exploration state, attempts, anti-fixation, reset/revisit/impossibility |
| `pxi` | Product context, broad opportunity discovery/evaluation, Product Quality Audit, validation plan and scoped execution plan |
| `ere` | Evolution & Release Engineering: version/API/schema/client/deployment inventory, contract compatibility/adapters, migration Expand/Contract analysis, risk/release/rollback/deprecation planning and feature-flag inventory (no production execution) |
| `peig` | Product Experience & Identity Governance: policy, 10-dimension product readiness audit, identity/attribution gate, permission-aware remediation plan |
| `csae` | Client Self-Service & Admin Experience: map/classify/config/roles/independence/verify (static, never universal template) |
| `cei` | Creative Experience Intelligence: run/opportunities/themes/events/schedule/aesthetic/studio/assets/trends |
| `gvei` | Game Visual & Experience Intelligence: intent/reference/bible/engines/gap/plan/validate |
| `gpci` | Game Product Completeness: discover, feature matrix, dependencies, assess, evidence-gated verify |
| `qep` | Quality Equivalence Principle: workload-invariant contracts, plan/start/update/status, drift, handoff/resume, multi-agent review |
| `graph` | Causal graph build/status/blast cone + standalone `index.html` (auto-updates stale graphs) |
| `git` | Local-only status, identity (read-only), log, checkpoint (existing identity; one-time Trust approval token required), restore with safety stash, explicit confirm and one-time Trust approval token |
| `observe` | Evidence ledger: evaluate/patterns/replay/report + decision/attempt/claim/record events |
| `trust` | Risk classification, permission decisions with approvals, untrusted-content scan, manifest, posture and audit log |
| `twin` | Project Digital Twin build/update/status/query/impact |
| `knowledge` | Claim ledger: add-source/add/list/check/synthesize/report |
| `repro` | Environment manifest, drift, symptom diagnosis and reproduction report |
| `arch` | Architecture health / technical debt scan, lifecycle, remediation plan |
| `econ` | Effort/infrastructure estimates and trade-off comparison |

The server name in `initialize.result.serverInfo` is `neuroforge`. Each new tool delegates to the same deterministic functions as its CLI command; no source edits are made by `dsi`, `aeaf`, `pxi`, `ere` or `peig`; `git restore` requires explicit `confirm: true` plus an exact, unexpired, single-use Trust `approval_id`; MCP cannot self-approve and `twin`/`arch`/`repro`/`graph` only write their own artifacts under `.neuroforge/`.
