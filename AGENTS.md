# NeuroForge v2

An ICM workspace that is also the NeuroForge engine. The folder is the architecture: a small router (`MAP.md`) points to numbered Markdown playbooks, reference shelves and thin deterministic tools. The model reads only the cards a task needs; the runtime turns those cards into evidence instead of hiding the rules in Python.

**AI-First, NeuroForge-Assisted.** The AI and the human keep decision authority. NeuroForge v2 offers route cards, checks, evidence and memory. It never forces a tool, never invents verification and never claims completion without fresh evidence.

## Where am I?

1. Read [MAP.md](MAP.md) for the master route table.
2. Open [CONTEXT.md](CONTEXT.md) for how the workspace is walked.
3. Follow the route named by [01_intake/ROUTING.md](01_intake/ROUTING.md).

## Where things live

| Folder | Holds |
|---|---|
| `00_identity/` | contract, cognitive sovereignty, boundaries |
| `01_intake/` | request modes, routing signals, question and check policy |
| `02_project_intelligence/` | stack, architecture, routes, models and health scan rules |
| `03_planning/` | blueprint, requirements discovery, acceptance and technology choice |
| `04_impact/` | blast radius and dependency playbook |
| `05_implementation/` | backend, frontend, data, security, tests, refactor and bug-fix playbooks |
| `06_verification/` | Quality Gate, test strategy, browser, database, performance and evidence |
| `07_debugging/` | root-cause, hypothesis ledger and bounded repair loop |
| `08_knowledge/` | cited engineering corpus and sources |
| `09_product/` | ten domain knowledge packs and the domain workbook |
| `10_memory/` | project decisions, lessons, sessions and handover templates |
| `11_operations/` | delivery, cost, capacity, runbook, load test, OpenAPI and research radar |
| `12_capabilities/` | legacy-command map, MCP tools, native DSI/PESM/AEAF/PXI/ERE command map, assistance contract and coverage workbook |
| `13_deep_source_intelligence/` | DSI: source acquisition, code archaeology, architecture/feature discovery, graphs, capability transfer, provenance and licensing |
| `14_precision_engineering/` | PESM: change scope, minimal-change, consistency, production safety, baseline/regression and diff/scope audit |
| `15_adaptive_exploration/` | AEAF: exploration state, strategy diversity, anti-fixation, independent reasoning, hypotheses/experiments and planner integration |
| `16_product_experience_intelligence/` | PXI: product understanding, broad opportunity discovery, UX/performance/workflow intelligence, Product Quality Audit and real validation |
| `17_evolution_release_engineering/` | ERE: version inventory, API/contract compatibility and adapters, Expand/Contract schema migrations, release/rollback/deprecation/feature-flag plans |
| `18_product_experience_identity_governance/` | PEIG: user-facing content, exposure/admin surface, identity/attribution, product-native behavior, metadata, remediation policy and Product Readiness report |
| `19_client_self_service_admin_experience/` | CSAE: project-specific Admin Capability Map, dynamic admin design, roles/permissions, config & integration schema, lifecycle, Client Independence score, admin verification |
| `20_creative_experience_intelligence/` | CEI: creative opportunities, safe theme tokens, seasonal/event experiences, aesthetic baseline, trends, assets and CSAE Creative Studio blueprint |
| `21_game_visual_experience_intelligence/` | GVEI: game visual intent, references by role, per-project Visual Bible, engine-aware cheap-first visual plans, gap analysis and evidence-gated validation |
| `22_game_product_completeness_intelligence/` | GPCI: game product completeness — genre/platform-aware feature discovery, standard settings/accessibility/subtitles/controls/save matrix, dependency checks, functional verification and GAME_PRODUCT_REQUIREMENTS |
| `23_anti_slop/` | NF-24 anti-slop UI/copy filter: `neuroforge antislop audit --project P --json [--browser-report report.json]`; upstream anti-slop by Miqdad Badjuber (MIT) is vendored in `23_anti_slop/vendor/anti-slop/`; HIGH findings fail the gate; static PASS never claims visual verification |
| `_templates/` | blank starters copied into projects and runs |
| `_tools/` | link checker, indexer, validator, walk test and workbook builder |
| `src/neuroforge/qep.py` + `12_capabilities/quality-equivalence-principle.md` | QEP (cross-cutting policy, not a domain): workload-invariant quality contracts, dependency/conflict-aware batching, evidence-based completion (IMPLEMENTED ≠ VERIFIED), drift detection, handoff/resume, multi-agent review |
| `src/neuroforge/` | thin runtime: router, project scan, quality gate, CLI and MCP |

## Native engineering domains

QEP (Quality Equivalence Principle) is non-negotiable and cross-cutting (not a route): every task keeps the same quality contract, acceptance criteria and verification depth whether there is 1 task or 1000; workload only changes scheduling/batching. `IMPLEMENTED` ≠ `VERIFIED` (evidence + passing checks + verified dependencies required), never silently compress quality, pause/narrow scope explicitly when capacity is limited, and record handoffs so context survives. Use `neuroforge qep` (CLI/MCP): contract, plan/start/update/status, drift, handoff/resume, review. DSI, PESM, AEAF, PXI, ERE and PEIG are native and evidence-backed: use `neuroforge dsi|pesm|aeaf|pxi|ere|peig` (or the same MCP tools). PEIG (NF-19) guarantees professional user-facing content, controlled information exposure, correct owner attribution and release readiness; `verify --peig` adds the required product-readiness audit. CSAE (NF-20) makes Client Independence by Design first-class: `neuroforge csae run|map|classify|config|roles|independence|verify` derives domain-specific admin modules/config/roles (never a universal admin template), separates content/business/integration/structural/deployment changes, enforces secret write-only policy and computes a weighted Client Independence Score. GPCI (NF-23) adds Game Product Completeness Intelligence: `neuroforge gpci run|discover|features|requirements|dependencies|assess|verify` discovers genre/platform/dialogue/multiplayer context and produces a complete game requirement matrix without a universal checklist — a menu option alone is never implemented and static signals are never verified without recorded functional evidence. GVEI (NF-22) adds Game Visual & Experience Intelligence: `neuroforge gvei run|intent|reference|bible|engines|gap|plan|validate` understands what 'better graphics', 'more realistic', 'more natural', 'cinematic' or a reference image mean, keeps a per-project Visual Bible, detects Godot/Unreal/Unity, plans cheap-first lighting/material/composition/environment changes without assuming an engine upgrade, and validates only with real before/after output evidence. CEI (NF-21) adds Creative Experience Intelligence: `neuroforge cei run|opportunities|themes|events|schedule|aesthetic|studio|assets|trends` proposes context-aware creative opportunities, validates safe design tokens (contrast/reduced-motion, no arbitrary CSS/JS), resolves seasonal/event schedules with fallback, plans Creative Studio controls through CSAE, runs static aesthetic baselines (never visual verification without browser) and evaluates trends without inventing evidence. Seven advanced capabilities extend existing domains via `neuroforge observe|trust|twin|knowledge|repro|arch|econ`, plus `neuroforge graph` (causal dependency graph with standalone `index.html`, auto-updated) and `neuroforge git` (status/identity/checkpoint/confirm-gated restore; local-only, never invents identity). DSI understands external sources broadly; PESM modifies narrowly with production safety; AEAF changes direction when evidence shows fixation; PXI discovers implicit product/experience requirements and audits complete products beyond explicitly requested features; ERE keeps API/schema/client contracts and production releases compatible over time (compatibility adapters, Expand/Contract, risk-based release/rollback/deprecation planning) and never executes production migrations/deployments automatically. Documentation never replaces executed tests and fresh evidence.

## The one rule

Read the smallest route, produce real evidence, pass the check, then move on. Do not complete a task on a claim alone.
