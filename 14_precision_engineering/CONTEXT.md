---
id: NF-15
type: map
title: Precision Engineering & Safe Modification (PESM)
description: Understand a mature production system broadly, modify only the smallest justified scope, preserve conventions and verify compatibility with evidence.
tags: [pesm, safe-modification, production-safety, scope, impact, regression]
---
# 14_precision_engineering - understand broadly, modify narrowly

One job: make every change to an existing or live project precise, production-aware and evidence-backed: **Understand Everything. Change Only What Is Necessary. Preserve Everything Else.**

## Inputs
- Working (this run): target project, requested change, explicit files/symbols and any existing baseline
- Reference (every run): `change-scope.md`
- Reference (every run): `minimal-change.md`
- Reference (every run): `consistency.md`
- Reference (every run): `production-safety.md`
- Reference (every run): `baseline-and-regression.md`
- Reference (every run): `verification-and-audit.md`
- Reference (every run): `default-workflow.md`
- Reference (every run): `integration-with-dsi-aeaf.md`

Do NOT load: unrelated modules or assume the target is an empty playground. The target is production: real users, data, contracts and UI conventions are assumed unless evidence proves otherwise.

## Process
1. `UNDERSTAND` the project, conventions, architecture and tests; scale depth to risk/complexity/impact.
2. `TRACE` the requested behavior across models, services, APIs, UI, jobs, config, permissions and tests; `MAP` explicitly requested vs dependent vs indirectly affected vs unrelated.
3. `ASSESS` impact, compatibility, database/API/UI/security/concurrency/deployment risks; run `python -m neuroforge pesm scope --project <path> --request "<change>" --files ... --json`.
4. `PLAN` the smallest complete change; capture a baseline with `python -m neuroforge pesm baseline --project <path> --scope <allowed files...> --json`.
5. `MODIFY` only within justified scope, preserving naming/style/UI/business logic; document unrelated findings, do not silently fix them.
6. `VERIFY` with relevant tests, regression checks and `python -m neuroforge verify --project <path> --pesm-baseline default ...`.
7. `AUDIT` the complete diff with `python -m neuroforge pesm audit --project <path> --json`; classify every changed file and report added dependent/safety changes explicitly.

## Outputs
- PESM change map (scope, conventions, impact, production safety, required checks)
- Baseline and diff/scope audit JSON; verification evidence with `scope_audit` check
- Traceable classification of all changed files and explicit unresolved risks

## Check
Scope audit passes, automated tests pass, fresh Quality Gate is PASS, every modified file has a traceable justification, and unrelated problems remain documented rather than folded into the change. Local tests passing is never claimed as proof of production safety.
