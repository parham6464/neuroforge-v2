---
id: NF-NATIVE
type: reference
title: Native v2 commands (DSI, PESM, AEAF, PXI, ERE, PEIG, Graph/Git, Observe/Trust/Twin/Knowledge/Repro/Arch/Econ)
description: Runtime and MCP entry points for the native engineering domains and the seven advanced capabilities.
tags: [dsi, pesm, aeaf, pxi, ere, peig, graph, git, observe, trust, twin, knowledge, repro, arch, econ, cli, mcp, capabilities]
---
# Native v2 capabilities

These are v2-native additions, not legacy v0.4.1 command names; the legacy coverage map remains unchanged.

| Native CLI | MCP tool | Purpose |
|---|---|---|
| `neuroforge dsi --source SRC [--target TGT] [--mode MODE] [--select IDS] [--out DIR] [--allow-clone] --json` | `dsi` | Static source inventory, AST/lexical structure and graphs, architecture reconstruction, full feature catalog/evaluation, target mapping, gated transfer plan and artifacts |
| `neuroforge pesm scope` / `baseline` / `audit --project P ... --json` | `pesm` | Change-scope map, conventions/impact/production safety, baseline snapshot and diff/scope audit; `verify --pesm-baseline` adds required `scope_audit` |
| `neuroforge aeaf <action> ... --json` | `aeaf` | Persistent exploration state, strategy classification, contextual anti-fixation, independent reasoning/reset, hypothesis/experiment tracking and evidence-gated impossibility |
| `neuroforge pxi brief` / `discover` / `audit` / `validate` / `run --project P --request ... [--measurements JSON] [--out DIR] --json` | `pxi` | Product context, broad opportunity registry/evaluation, evidence-based Product Quality Audit, category-specific validation plan and scoped execution plan |
| `neuroforge ere inventory` / `contracts --old-contract OLD --new-contract NEW [--direction response\|request]` / `schema` / `risk` / `plan` / `run` / `deprecation --deprecation-action ... --project P --json` | `ere` | Version/client/deployment inventory, direction-aware JSON/OpenAPI compatibility and adapter plan, migration Expand/Contract/legacy-reference analysis, risk-based release/rollback/verification plan, durable deprecation lifecycle and feature-flag inventory |
| `neuroforge peig policy` / `audit` / `identity` / `remediate` / `run --project P [--request ..] [--out DIR] --json` | `peig` | Product Experience & Identity Governance: 10-dimension product readiness audit, product policy, identity/attribution gate, permission-aware remediation plan and artifacts; `verify --peig` adds required `product_readiness_audit` |
| `neuroforge graph --project P [--html\|--no-html] [--output FILE] [--max-nodes N] [--diff TEXT\|--diff-file F] [--changed-file X] [--no-build] --json` | `graph` | Causal dependency graph (EXTRACTED imports + INFERRED API calls), hot/god nodes, blast cone, auto-update and standalone interactive `index.html` |
| `neuroforge git status\|identity\|log\|checkpoint\|restore --project P [--message M] [--ref R] [--confirm] [--no-backup] --json` | `git` | Local-only Git helpers; identity inspection never edits config; restore preview without `--confirm`, keeps safety stash, never touches remotes |
| `neuroforge observe evaluate\|patterns\|replay\|report\|decision\|attempt\|claim\|record --project P ... --json` | `observe` | Evidence ledger auto-fed by `verify`, verified-vs-self-reported evaluation, failure patterns, false-completion detection and timeline reconstruction |
| `neuroforge trust classify\|evaluate\|manifest\|scan-content\|audit-log\|approve\|posture --project P ... --json` | `trust` | Actor/tool permission model, LOW–CRITICAL risk classification, path/command policies, untrusted-content scan, scoped approvals and audit log |
| `neuroforge twin build\|update\|status\|query\|impact\|report --project P [--query Q] [--file F --depth N --refresh] --json` | `twin` | Incremental Project Digital Twin with EXTRACTED/INFERRED confidence, staleness, query and layered impact (routes/models/tests/deploy/security) |
| `neuroforge knowledge add-source\|add\|list\|check\|synthesize\|report --project P ... --json` | `knowledge` | Provenance-aware claim ledger, version/staleness/deprecation/contradiction checks, evidence-only synthesis |
| `neuroforge repro manifest\|drift\|diagnose\|report --project P [--other MANIFEST] [--symptom S] --json` | `repro` | Secret-free environment manifest, declaration/cross-machine drift, symptom diagnosis and reproduction report |
| `neuroforge arch scan\|list\|ack\|verify\|remediate-plan --project P ... --json` | `arch` | Circular deps, coupling, god objects, complexity, duplication, dead-code candidates, missing tests, dependency risks, transparent priority and debt lifecycle |
| `neuroforge econ estimate\|compare\|templates\|report --project P [--inputs JSON] [--prices JSON] [--alternatives JSON] [--priorities JSON] --json` | `econ` | Range-based effort/infra estimates with assumptions/uncertainty; weighted comparison only with owner-supplied priorities; never auto-selects cheapest |

All are integrated into `plan` (`dsi`, `pesm`, `aeaf`, `pxi`, `ere`, `peig`, `advanced_capabilities` fields and route maps `NF-14`…`NF-19`), `impact` exposes additive `evolution_impact` and `twin_impact`, `verify` records an observability event and optionally runs PEIG (`--peig`), and `assist`/`capabilities` advertise them. See the domain cards in `13_deep_source_intelligence/CONTEXT.md` … `18_product_experience_identity_governance/CONTEXT.md` and [advanced-engineering-intelligence.md](advanced-engineering-intelligence.md).
