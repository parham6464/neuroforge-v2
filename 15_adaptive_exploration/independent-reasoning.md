---
id: AEAF-04
type: reference
title: Independent reasoning and reset
description: Reconstruct the problem from the original objective and verified evidence when fixation is detected.
tags: [aeaf]
---

# Independent reasoning and reset

`generate_reset_brief` returns an independent pass that sets aside the preferred strategy and includes: original objective, exact hard constraints, revisable assumptions, verified facts, recovered/excluded possibilities, questions (What if my initial interpretation was wrong? What am I assuming? What would I do with no prior attempts? Is the architecture the blocker? What would falsify the explanation?), multiple perspectives and next experiments. It records a mode transition reason. It must actually inform strategy selection in planning, not be a decorative report.
