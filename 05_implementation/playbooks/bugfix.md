---
id: NF-BUGFIX
type: playbook
title: Bug fix playbook
description: Reproduce, isolate, fix the cause, lock it with a regression test.
tags: [bugfix, debugging]
---
# Bug fix playbook

1. Reproduce with the smallest command/test/request; save the failing output.
2. Follow `../07_debugging/CONTEXT.md`; state one hypothesis and one discriminating check at a time.
3. Fix the root cause at the appropriate layer, not by weakening the test or swallowing the error.
4. Add a regression test that fails on the old behavior and passes now.
5. Check adjacent paths for the same fault pattern.
