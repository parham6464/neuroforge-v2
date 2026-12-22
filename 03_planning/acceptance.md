---
id: NF-ACCEPTANCE
type: reference
title: Acceptance criteria and definition of done
description: Testable completion conditions for software changes.
tags: [acceptance, done]
---
# Definition of done

A software change is ready to call complete only when:

1. The requested behavior exists and follows surrounding project patterns.
2. Existing behavior outside scope is preserved; no unrelated refactor hides the change.
3. The relevant automated test exists and passes, or the missing test is explicitly reported.
4. Security, authorization and input-handling risks for the changed boundary were considered.
5. A real runtime/browser/database check was performed when the change affects those surfaces.
6. The Quality Gate is `PASS`; `FAIL`, `INCOMPLETE`, skipped required checks or "should work" are not completion.
7. The final report separates verified facts from untested limits.

For `report` mode, done means findings are evidence-backed and no source files were edited.
