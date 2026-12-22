---
id: NF-REPAIR
type: reference
title: Bounded repair loop
description: Snapshot, fix, validate, review and rollback on repeated failure.
tags: [debugging, repair, rollback]
---
# Bounded repair loop

1. Snapshot or use version control before a risky edit.
2. Apply one smallest fix to the root cause.
3. Validate with targeted failing test, then adjacent tests.
4. Review the diff for shortcuts, removed assertions, secret leaks and out-of-scope edits.
5. On repeated failure, rollback to the last known good state and reassess; do not loop an identical attempt.
6. Never auto-delete data or alter protected/irrelevant files as a repair shortcut.
