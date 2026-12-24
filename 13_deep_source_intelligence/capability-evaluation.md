---
id: DSI-08
type: reference
title: Capability evaluation
description: Evaluate every discovered capability from engineering, security, license, performance and integration perspectives.
tags: [dsi]
---

# Capability evaluation

For each feature evaluate: description, source locations, modules, dependencies, complexity, integration requirements, security implications, licensing constraints, performance implications, architectural compatibility, expected benefits, conflicts, required adaptations, verification strategy and tier.

- **Tiers:** essential, high-value, advanced, optional enhancement, infrastructure/maintenance, requires prerequisite, incompatible/unsafe.
- **Runtime:** `evaluate_features`; output `CAPABILITY_EVALUATION.md/json` (`tier`, `transfer_recommendation`, `security_implications`, `licensing_constraints`).
- **Check:** preserve all discovered features including ones not selected; `security_review_required` and license gates are never hidden; no claim of perfection without evidence.
