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
