---
id: DSI-11
type: reference
title: Integration planning
description: Turn a transfer plan into a minimal, compatibility-preserving integration change.
tags: [dsi]
---

# Integration planning

- **Outputs:** target integration points, dependency adaptations, compatibility tests, migration/rollback notes, UI/API consistency checks and staged implementation steps.
- **Rules:** follow `14_precision_engineering/CONTEXT.md`; reuse target abstractions; do not import unrelated source architecture; preserve users/data/contracts; require explicit approval for destructive or production actions.
- **Check:** every planned file/change traces to a selected capability and acceptance criterion.
