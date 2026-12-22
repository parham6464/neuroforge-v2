---
id: NF-10
type: map
title: Project memory
description: Durable decisions, failures, sessions and handover in the target project.
tags: [memory, adr, handover]
---
# 10_memory - state lives on disk

One job: record durable facts in the target project's `.neuroforge/memory/` without duplicating general rules.

## Inputs
- Working (this run): a decision, failure lesson, session note or handover
- Reference (every run): `memory-model.md`

Do NOT load: old sessions unrelated to the task. Search by project and keyword.

## Process
1. Use `python -m neuroforge memory search "<query>" --project <path> --json` or `memory add ...`.
2. Use `record_decision`/ADR for architecture choices with context, alternatives and consequences.
3. Record a failure lesson only when it changes future behavior; include the evidence.
4. Keep one fact in one entry; link instead of copying.
5. Update or supersede an ADR explicitly instead of silently rewriting history.

## Outputs
- `.neuroforge/memory/decisions/*.md`, `lessons/*.md`, `sessions/*.md`, `handover.md`

## Check
The entry has date, project, source/evidence and owner; a cold reader can tell whether it is still active.
