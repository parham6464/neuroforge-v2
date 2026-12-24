---
id: AEAF-01
type: reference
title: Exploration state
description: Persist task-scoped objective, constraints, assumptions, attempts, hypotheses and mode transitions under .neuroforge/aeaf.
tags: [aeaf]
---

# Exploration state

State fields: `original_objective`, `hard_constraints`, `soft_assumptions` (confidence/revisable/rejected), `current_interpretation`, `hypotheses`, `attempts`, `failed_approaches`, `unexplored_alternatives`, `contradictory_evidence`, `verified_limitations`, `blockers`, `uncertainties`, `reopened_approaches`, `search_boundary`, `exploration_mode` and `transitions`.

Use `aeaf.new_state`, `save_state`, `load_state`, `load_latest_state` (`.neuroforge/aeaf/<task-id>.json` plus `latest.json`). State is task-scoped and lightweight; do not duplicate memory/evidence already stored elsewhere.
