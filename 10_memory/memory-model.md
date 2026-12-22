---
id: NF-MEMMODEL
type: reference
title: Project memory model
description: Entry types, status and staleness.
tags: [memory, schema]
---
# Memory model

| Type | Home | Required fields |
|---|---|---|
| Decision (ADR) | `.neuroforge/memory/decisions/NNNN-slug.md` | date, status, context, decision, consequences |
| Failure lesson | `.neuroforge/memory/lessons/slug.md` | date, symptom, root cause, prevention, evidence |
| Session | `.neuroforge/memory/sessions/YYYY-MM-DD-slug.md` | goal, outcome, verified checks, files, next step |
| Handover | `.neuroforge/memory/handover.md` | current state, done, not done, risks, exact next action |

Memory is fallible. A claim tied to a file may be stale if that file changed; re-check before relying on it. Never store secrets, tokens or private user data in memory.
