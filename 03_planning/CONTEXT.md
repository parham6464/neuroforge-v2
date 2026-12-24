---
id: NF-03
type: map
title: Planning and blueprints
description: Turn a request and scan into a small checked blueprint with acceptance criteria.
tags: [planning, blueprint, requirements]
---
# 03_planning - a living blueprint, not a novel

One job: decide the smallest complete change and write how it will be checked.

## Inputs
- Working (this run): request, intake route and fresh project scan
- Reference (every run): `blueprint.md`
- Reference (every run): `requirements-discovery.md`
- Reference (every run): `acceptance.md`
- Reference (every run): `tech-selection.md`
- Reference (every run): `../15_adaptive_exploration/planner-integration.md`

Do NOT load: implementation details before the affected boundary is known.

## Process
1. Restate the goal in the user's language and list assumptions.
2. Surface explicit and implicit requirements; consult `../09_product/CONTEXT.md` when a product domain matches.
3. Break work into ordered steps; each step names a playbook, a file boundary and a check.
4. Define acceptance criteria that can be observed and a rollback for risky edits.
5. Revise the blueprint whenever new evidence contradicts it. The blueprint is advisory; the AI/human may reject or reshape it.

## Outputs
- Blueprint JSON/Markdown with `goal`, `steps`, `acceptance_criteria`, `risks`, `affected_files`, `open_questions`, `rollback`

## Check
Every step has a concrete check; every acceptance criterion is testable or explicitly marked unverified; risks and unknowns are not hidden.
