---
id: AEAF-06
type: reference
title: Hypotheses and experiments
description: Track proposals, evidence, expected vs actual observations and confidence updates.
tags: [aeaf]
---

# Hypotheses and experiments

Each hypothesis records proposal, why it might work, supporting/contradictory evidence, expected observation, experiment(s), actual observations, result, confidence and continue/revise/reject decision. Design experiments to distinguish competing explanations; prefer high-information, low-cost, non-destructive probes. For financial/trading tasks use realistic out-of-sample/walk-forward evaluation and treat overfitting as a failure mode. Runtime: `add_hypothesis`, `record_experiment`, `aeaf hypothesis/experiment`.
