---
id: NF-TESTING
type: playbook
title: Testing implementation
description: Behavior-focused tests with real boundaries and negative cases.
tags: [testing, tdd, regression]
---
# Testing playbook

1. For a bug, reproduce it with a failing test before the fix; keep it after the fix.
2. Assert observable behavior and persisted state, not private implementation details.
3. Include at least one failure/negative or authorization case when the boundary has one.
4. Use real local SQLite/temp files/loopback HTTP where practical; mock only external paid/network boundaries.
5. Avoid tests that always pass, assertions inside swallowed exceptions or broad snapshots that hide regressions.
6. Run the targeted test first, then the relevant suite, then the Quality Gate.
