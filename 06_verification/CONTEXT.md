---
id: NF-06
type: map
title: Verification and Quality Gate
description: Execute fresh checks, save evidence and report only what passed.
tags: [verification, quality-gate, evidence]
---
# 06_verification - proof before completion

One job: run the checks that can falsify a completion claim and record what happened.

## Inputs
- Working (this run): the changed project tree and acceptance criteria
- Reference (every run): `quality-gate.md`
- Reference (every run): `test-strategy.md`
- Reference (every run): `browser-audit.md`
- Reference (every run): `database-testing.md`
- Reference (every run): `performance.md`
- Reference (every run): `security-review.md`
- Reference (every run): `evidence.md`
- Reference (every run): `../14_precision_engineering/verification-and-audit.md`

Do NOT load: all verification sub-playbooks when only one surface is affected. Always read the gate itself.

## Process
1. Choose the real checks for the changed surface: tests, lint/build, browser, database, security.
2. Run `python -m neuroforge verify --project <path> --label <name> [--test-cmd ...] [--lint-cmd ...] [--url ...] --json`.
3. Inspect every check status and command output; required checks that were not run make the gate `INCOMPLETE`.
4. If the gate is `FAIL`, return to debugging; never edit the report to say pass.
5. Attach/link the evidence file; summarize verified vs unverified in the user's language.

## Outputs
- `.neuroforge/evidence/<label>-<hash>.json`
- Final gate status `PASS`, `FAIL` or `INCOMPLETE`

## Check
The runtime exits 0 only for `PASS`; every required check has executed evidence; no critical/high finding remains unresolved.
