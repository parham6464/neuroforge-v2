---
id: NF-05
type: map
title: Implementation playbooks
description: Smallest correct change, tests, security and surrounding conventions.
tags: [implementation, coding, playbooks]
---
# 05_implementation - produce the smallest complete change

One job: implement the blueprint without breaking boundaries or inventing patterns.

## Inputs
- Working (this run): accepted blueprint, impact report and target files
- Reference (every run): `playbooks/backend.md`
- Reference (every run): `playbooks/frontend.md`
- Reference (every run): `playbooks/database.md`
- Reference (every run): `playbooks/security.md`
- Reference (every run): `playbooks/testing.md`
- Reference (every run): `playbooks/bugfix.md`
- Reference (every run): `playbooks/refactor.md`
- Reference (every run): `playbooks/quality.md`
- Reference (every run): `../14_precision_engineering/CONTEXT.md`

Do NOT load: all eight playbooks when only one boundary is involved. Open the matching playbook plus testing and security.

## Process
1. Read the target files and one nearby example of the same pattern.
2. Pick the boundary playbook(s): backend, frontend, database, security, bugfix or refactor.
3. Make the smallest coherent edit; avoid drive-by formatting or unrelated dependencies.
4. Add or update the regression test beside existing tests.
5. Run the narrowest relevant check after each logical change, then hand to `../06_verification/CONTEXT.md`.

## Outputs
- Source/docs/test edits within scope
- Short change notes naming files and checks

## Check
Diff matches the blueprint, no unrelated files, tests cover the new behavior, and the final Quality Gate passes.
