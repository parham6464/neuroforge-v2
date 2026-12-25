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
| `_templates/` | blank starters copied into projects and runs |
| `_tools/` | link checker, indexer, validator, walk test and workbook builder |
| `src/neuroforge/` | thin runtime: router, project scan, quality gate, CLI and MCP |

## Native engineering domains

DSI, PESM, AEAF, PXI, ERE and PEIG are native and evidence-backed: use `neuroforge dsi|pesm|aeaf|pxi|ere|peig` (or the same MCP tools). PEIG (NF-19) guarantees professional user-facing content, controlled information exposure, correct owner attribution and release readiness; `verify --peig` adds the required product-readiness audit. Seven advanced capabilities extend existing domains via `neuroforge observe|trust|twin|knowledge|repro|arch|econ`, plus `neuroforge graph` (causal dependency graph with standalone `index.html`, auto-updated) and `neuroforge git` (status/identity/checkpoint/confirm-gated restore; local-only, never invents identity). DSI understands external sources broadly; PESM modifies narrowly with production safety; AEAF changes direction when evidence shows fixation; PXI discovers implicit product/experience requirements and audits complete products beyond explicitly requested features; ERE keeps API/schema/client contracts and production releases compatible over time (compatibility adapters, Expand/Contract, risk-based release/rollback/deprecation planning) and never executes production migrations/deployments automatically. Documentation never replaces executed tests and fresh evidence.

## The one rule

Read the smallest route, produce real evidence, pass the check, then move on. Do not complete a task on a claim alone.
