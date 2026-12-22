---
id: NF-BLUEPRINT
type: reference
title: Blueprint fields
description: Required fields and quality bar for a NeuroForge v2 plan.
tags: [planning, blueprint]
---
# Blueprint

| Field | Meaning |
|---|---|
| `goal` | One sentence in the user's language preserving their intent |
| `steps` | Ordered objects with `title`, `description`, `map`, `check` |
| `affected_files` | Files or directories expected to change, or `unknown` |
| `acceptance_criteria` | Observable pass conditions, including regression coverage |
| `risks` | Technical/product/safety risks and mitigation |
| `open_questions` | Only questions that can change the outcome |
| `rollback` | How to undo or isolate the change |

A plan with seven dramatic phases and no check is worse than three real steps. Include a fresh scan/evidence step and a final verification step by default.
