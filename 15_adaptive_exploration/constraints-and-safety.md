---
id: AEAF-09
type: reference
title: Constraints and safety boundaries
description: Keep hard user/legal/safety constraints fixed while allowing soft assumptions to be revised.
tags: [aeaf]
---

# Constraints and safety boundaries

Hard constraints: explicit user constraints, legal/safety requirements, verified environmental limitations, resource/permission limits. Soft assumptions: preferred architecture, initial strategy, expected behavior, unverified performance limits, agent-chosen tools. Never relax hard constraints in the name of exploration; check proposed strategies with `check_strategy_against_constraints`. Exploration may broaden investigation, never permissions/authorization/production safety. Claim impossibility only with a recorded verified limitation + evidence + search boundary (`record_verified_limitation`, `impossibility_assessment`).
