---
id: AEAF-10
type: reference
title: Planner integration
description: Make AEAF participate in actual planning, not just reports.
tags: [aeaf]
---

# Planner integration

`neuroforge plan` includes an `aeaf` block. If active `.neuroforge/aeaf/` state is relevant and fixation/stagnation is detected, the planner injects route `NF-16` and actionable guidance (reset independent reasoning, alternative families, revisit assumptions, experiment, or escalation). The planner can request alternative strategies, replan after meaningful failure, recover narrowed search space and stop unproductive repetition. DSI supplies deeper source understanding; PESM ensures alternative hypotheses still produce minimal, safe modifications.
