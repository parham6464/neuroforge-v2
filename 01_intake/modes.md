---
id: NF-MODES
type: reference
title: The three working modes
description: Report, Debug and Full Engineering, with explicit boundaries.
tags: [modes, planning]
---
# Three modes only

| Mode | When | May edit project files? | Must produce |
|---|---|---|---|
| `report` | inspect, explain, audit, status, review without changing code | No | Evidence-backed findings with file/line or command output; unknown items labeled |
| `debug` | bug, failing test, crash, regression, root-cause fix | Yes, bounded by the fix | Reproduction, root cause, failing-then-passing check and regression test |
| `full_engineering` | feature, improvement, refactor, redesign, production readiness | Yes | Smallest complete change, tests and fresh Quality Gate evidence |

Signals are bilingual (Persian and English). Explicit mode flags win over keyword hints. If the request is ambiguous between report and change, start read-only and state the assumption rather than silently editing.
