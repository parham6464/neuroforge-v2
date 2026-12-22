---
id: NF-11
type: map
title: Operations and delivery
description: Deployment, capacity, cost, runbooks, OpenAPI, load tests and research radar.
tags: [operations, deployment, cost, runbook]
---
# 11_operations - plan operations without pretending to execute them

One job: turn constraints into a proportional delivery and operations plan with clear approval gates.

## Inputs
- Working (this run): stack, expected load, budget, deployment constraints
- Reference (every run): `deployment.md`
- Reference (every run): `capacity-cost.md`
- Reference (every run): `runbook.md`
- Reference (every run): `contracts.md`
- Reference (every run): `research-radar.md`

Do NOT load: every operations card for a small code fix.

## Process
1. Read the stack and constraints; choose the simplest topology that meets them.
2. Separate measured facts from assumptions and estimates.
3. For capacity use Little's Law arithmetic; for cost require a dated price catalog from the user.
4. Write a runbook with pre-checks, deploy, verify, rollback and rollback verification.
5. Deployment/publishing always requires explicit user approval; never perform it silently.

## Outputs
- Deployment strategy, capacity/cost estimate, runbook or contract review

## Check
Assumptions, unknowns and approval points are explicit; no live price or traffic number is invented.
