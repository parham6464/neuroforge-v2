---
id: NF-04
type: map
title: Change impact
description: Know what moves before touching shared code or contracts.
tags: [impact, dependencies, blast-radius]
---
# 04_impact - what moves if this changes?

One job: make blast radius explicit before editing.

## Inputs
- Working (this run): expected files or symbols and fresh scan
- Reference (every run): `blast-radius.md`
- Reference (every run): `dependency-graph.md`

Do NOT load: every source file. Run the impact helper and open only named dependents.

## Process
1. List expected changed paths.
2. Run `python -m neuroforge impact --project <path> <files...> --json`.
3. Read direct and transitive dependents, affected tests and risk reasons; verify surprising ones in source.
4. Add migration and rollback notes to the blueprint.
5. State unknowns when an edge crosses dynamic dispatch, reflection, templates, configuration or external consumers.

## Outputs
- Impact JSON or summary with dependents, tests, risk and unknowns

## Check
For every claimed "nothing else is affected", point to the dependency evidence; otherwise say the impact is unknown.
