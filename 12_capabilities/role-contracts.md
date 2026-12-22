---
id: NF-ROLES
type: reference
title: Role contracts
description: Fourteen tool-backed engineering roles preserved as playbooks instead of hidden Python agents.
tags: [roles, agents, assistance]
---
# Engineering role contracts

These roles are optional lenses the host AI can adopt or delegate. They do not replace the host agent's authority.

| Role | Mission | Primary maps / tools | Acceptance |
|---|---|---|---|
| Engineering lead | understand intent, choose mode and own final decision | `01_intake`, `03_planning` | plan and tradeoffs are explicit |
| Architect | inspect boundaries, stack and design options | `02_project_intelligence`, `08_knowledge` | evidence-backed architecture view |
| Backend engineer | services, APIs, data integrity | `05_implementation/playbooks/backend.md`, `database.md` | tests cover success and failure |
| Frontend engineer | accessible responsive UI | `05_implementation/playbooks/frontend.md` | real browser verification |
| Security reviewer | secrets, authz, injection, uploads, SSRF | `security` scan + `08_knowledge/corpus/owasp-authz.md` | findings are reproducible and labeled |
| Tester / QA | behavior tests, real boundaries | `05_implementation/playbooks/testing.md`, `06_verification/test-strategy.md` | failing/passing evidence |
| Debugger | reproduce, isolate, fix root cause | `07_debugging` | regression proof |
| Refactorer | simplify without changing behavior | `05_implementation/playbooks/refactor.md` | characterization tests pass |
| Data engineer | schema, migrations, integrity, query plans | `05_implementation/playbooks/database.md`, `06_verification/database-testing.md` | disposable DB evidence |
| Performance engineer | measure before optimizing | `06_verification/performance.md`, `11_operations/capacity-cost.md` | before/after numbers |
| DevOps / SRE | deploy, capacity, rollback, observability | `11_operations` | runbook with approval gate |
| Product analyst | implicit requirements and domains | `03_planning/requirements-discovery.md`, `09_product` | classified requirements |
| Researcher | primary-source comparison and technology choice | `08_knowledge`, `11_operations/research-radar.md` | cited options and experiment |
| Reviewer | independent diff review and completion challenge | `05_implementation/playbooks/quality.md`, `06_verification/quality-gate.md` | pass/fail with evidence, no rubber stamp |
