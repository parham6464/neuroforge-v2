# Advanced Engineering Intelligence (cross-domain implementation map)
Seven advanced capabilities + PEIG are integrated into existing domains instead of inventing parallel systems. Each has a deterministic native module, CLI command, MCP tool, artifact folder, planner advisory snapshot (`plan.advanced_capabilities`, `plan.peig`) and tests.

| Capability | Canonical home | Module / CLI / MCP | Durable state / artifacts |
|---|---|---|---|
| A · Engineering Observability & Evaluation | Verification + Memory/Operations | `observability.py` / `neuroforge observe` / `observe` | `.neuroforge/obs/ledger.jsonl` (auto-fed by `verify`), `evaluation.json` |
| B · Secure Execution & Trust Boundary | Security + Operations | `trust.py` (+ `security.py`) / `neuroforge trust` / `trust` | `.neuroforge/trust/audit.jsonl`, `approvals.jsonl` |
| C · Project Digital Twin | Project Intelligence + Impact | `twin.py` (+ analyzer/graph) / `neuroforge twin` / `twin` | `.neuroforge/twin/twin.json`, `SUMMARY.md`; `impact.twin_impact` |
| D · Knowledge Integrity & Research Intelligence | Knowledge/DSI/Research | `knowledge.py` / `neuroforge knowledge` / `knowledge` | `.neuroforge/knowledge/claims.json` |
| E · Engineering Reproducibility | Operations + Verification/ERE | `repro.py` / `neuroforge repro` / `repro` | `.neuroforge/repro/environment.json`, `REPORT` |
| F · Technical Debt & Architecture Health | Implementation + Verification | `archhealth.py` / `neuroforge arch` / `arch` | `.neuroforge/arch/scan.json`, `debt.json` |
| G · Engineering Economics | Planning + Operations | `economics.py` / `neuroforge econ` / `econ` | `.neuroforge/econ/economics_report.json/.md` |
| PEIG (NF-19) | New governance domain | `peig.py` / `neuroforge peig`, `verify --peig` / `peig` | `.neuroforge/peig/*` reports & policies |
| CSAE (NF-20) | New product-architecture domain | `csae.py` / `neuroforge csae` / `csae` | `.neuroforge/csae/*` Admin Capability Map, config schema, role matrix, independence & verification |
| CEI (NF-21) | Creative experience domain | `cei.py` / `neuroforge cei` / `cei` | `.neuroforge/cei/*` Creative Brief, Theme Pack, Event Calendar, Creative Studio plan, Aesthetic & Asset/Trend reports |
| GVEI (NF-22) | Game visual experience domain | `gvei.py` / `neuroforge gvei` / `gvei` | `.neuroforge/gvei/*` GVEI report, GAME_VISUAL_BIBLE, validation-log |
| GPCI (NF-23) | Game product completeness domain | `gpci.py` / `neuroforge gpci` / `gpci` | `.neuroforge/gpci/*` GAME_PRODUCT_REQUIREMENTS, verification-log |
| Causal graph + Git | Project Intelligence + Operations | `graph.py`, `gitops.py` / `neuroforge graph`, `git` / `graph`, `git` | `.neuroforge/graph/graph.json`, `index.html`, `GRAPH_REPORT.md` |

Coordination examples: schema/API changes flow through `impact` (PESM, ERE `evolution_impact`, twin `twin_impact`); verification writes an observability event; PEIG reads `security_scan` and `gitops.identity`; git restore is governed by trust risk; graph auto-refreshes on plan/Graph page. Activation is context-driven; trivial internal changes do not run heavy audits. Source references: `18_product_experience_identity_governance/CONTEXT.md`, `19_client_self_service_admin_experience/CONTEXT.md`, `02_project_intelligence/digital-twin.md`, `02_project_intelligence/causal-graph.md`, `05_implementation/architecture-health-debt.md`, `06_verification/engineering-observability.md`, `08_knowledge/knowledge-integrity-research.md`, `11_operations/secure-execution-trust.md`, `11_operations/engineering-reproducibility.md`, `11_operations/engineering-economics.md`.
