---
id: NF-TESTSTRAT
type: reference
title: Test strategy
description: Pick the narrowest real checks that cover changed behavior.
tags: [testing, strategy]
---
# Test strategy

1. Start with a test that would fail if the change were reverted.
2. Use the project's existing runner; do not add a new test framework for one test.
3. Cover normal, negative and boundary paths; for auth/data changes include object ownership and persistence.
4. Run targeted test first, then broader suite/lint/build.
5. Browser checks are required for visual/interaction changes; database assertions for persistence/migrations.
6. Record actual command, duration, exit code and output preview.
