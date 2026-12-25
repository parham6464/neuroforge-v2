# NeuroForge v2 — Master Map

The master map is a catalog, not the library. Each row is a route. Read only the entry named by the task's row plus its declared inputs. `_tools/validate_map.py` checks that every row resolves and every legacy capability has a home.

| ID | Area | Entry file | Read when | Check / output |
|---|---|---|---|---|
| `NF-00` | Identity and boundaries | [00_identity/CONTEXT.md](00_identity/CONTEXT.md) | Always | Contract and decision boundary are explicit |
| `NF-01` | Intake and steering | [01_intake/CONTEXT.md](01_intake/CONTEXT.md) | Always | Mode and selected routes written in the plan |
| `NF-02` | Project intelligence | [02_project_intelligence/CONTEXT.md](02_project_intelligence/CONTEXT.md) | Any request touching a project tree | Fresh scan evidence or honest `not_run` |
| `NF-03` | Planning | [03_planning/CONTEXT.md](03_planning/CONTEXT.md) | Before multi-step engineering work | Blueprint with acceptance criteria and risks |
| `NF-04` | Change impact | [04_impact/CONTEXT.md](04_impact/CONTEXT.md) | Before changing shared code, APIs or models | Dependents, tests and unknowns listed |
| `NF-05` | Implementation playbooks | [05_implementation/CONTEXT.md](05_implementation/CONTEXT.md) | When producing or repairing code | Smallest change plus regression test |
| `NF-06` | Verification and Quality Gate | [06_verification/CONTEXT.md](06_verification/CONTEXT.md) | Before any completion claim | Fresh command/browser/database evidence |
| `NF-07` | Debugging and repair | [07_debugging/CONTEXT.md](07_debugging/CONTEXT.md) | Bug, crash, failing test or regression | Reproduced cause and failing-then-passing check |
| `NF-08` | Engineering knowledge | [08_knowledge/CONTEXT.md](08_knowledge/CONTEXT.md) | A design or risk decision needs cited guidance | Source-cited rule, no unsourced certainty |
| `NF-09` | Product domain packs | [09_product/CONTEXT.md](09_product/CONTEXT.md) | Product, workflow or implicit requirement discovery | Classified requirements and domain risks |
| `NF-10` | Project memory | [10_memory/CONTEXT.md](10_memory/CONTEXT.md) | Recording a decision, lesson, session or handover | Dated entry with one home |
| `NF-11` | Operations and delivery | [11_operations/CONTEXT.md](11_operations/CONTEXT.md) | Deploy, capacity, cost, runbook, contract or research | Plan and explicit approval gate |
| `NF-12` | Capabilities and compatibility | [12_capabilities/CONTEXT.md](12_capabilities/CONTEXT.md) | Integrating Studio, MCP, legacy CLI or host tools | Capability row plus honest availability |
| `NF-13` | Legacy command router | [12_capabilities/legacy-command-map.md](12_capabilities/legacy-command-map.md) | Invoking any pre-v2 command name | Playbook route or implemented runtime command |
| `NF-14` | Deep Source Intelligence (DSI) | [13_deep_source_intelligence/CONTEXT.md](13_deep_source_intelligence/CONTEXT.md) | External/local repository reading, architecture reconstruction, feature discovery, capability mapping/transfer | Evidence-backed inventory, graphs, feature catalog/evaluation, license/transfer plan |
| `NF-15` | Precision Engineering & Safe Modification (PESM) | [14_precision_engineering/CONTEXT.md](14_precision_engineering/CONTEXT.md) | Any modification to an existing/live project (automatic default) | Scoped change map, production safety review, baseline and diff/scope audit |
| `NF-16` | Adaptive Exploration & Anti-Fixation (AEAF) | [15_adaptive_exploration/CONTEXT.md](15_adaptive_exploration/CONTEXT.md) | Repeated failures, stagnation, alternative strategy or hypothesis decisions | Exploration state, anti-fixation signals/reset and next distinct strategy |
| `NF-17` | Product Experience Intelligence (PXI) | [16_product_experience_intelligence/CONTEXT.md](16_product_experience_intelligence/CONTEXT.md) | Product/feature creation or change, UX, performance, workflow, completeness and multi-actor concerns | Product context, full opportunity registry, evidence-based audit, validation and scoped execution plan |
| `NF-18` | Evolution & Release Engineering (ERE) | [17_evolution_release_engineering/CONTEXT.md](17_evolution_release_engineering/CONTEXT.md) | API/schema/client contract change, migration, deprecation, rollback or release/deployment risk | Version inventory, compatibility matrix, breaking-change and Expand/Contract analysis, risk-based release/rollback/deprecation plan |
| `NF-19` | Product Experience & Identity Governance (PEIG) | [18_product_experience_identity_governance/CONTEXT.md](18_product_experience_identity_governance/CONTEXT.md) | Any user-facing UI/copy/metadata, admin-surface exposure, identity/attribution, commit or release change | Product readiness report, identity/policy artifacts and permission-aware remediation plan |
