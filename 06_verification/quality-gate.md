---
id: NF-GATE
type: reference
title: Quality Gate rules
description: PASS requires executed evidence; FAIL and INCOMPLETE are distinct.
tags: [verification, gate]
---
# Quality Gate

| Status | Meaning | Exit code |
|---|---|---|
| `PASS` | Every required check ran and passed; no critical/high security finding | 0 |
| `FAIL` | At least one required check ran and failed | 1 |
| `INCOMPLETE` | Required evidence is missing, blocked, skipped or only assumed | 2 |

The runtime executes supplied test/lint commands, scans static security patterns when requested or by default during verify, and records output previews with durations. Supplying no test command and no URL leaves tests missing, which is `INCOMPLETE` unless the project has auto-discoverable checks and `--auto-discover` was used. A browser URL adds a real HTTP/browser-surface check; it does not turn missing tests into PASS.
