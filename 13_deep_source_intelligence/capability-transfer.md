---
id: DSI-10
type: reference
title: Capability transfer
description: Plan and execute engineering adaptation of selected capabilities, never blind code copying.
tags: [dsi]
---

# Capability transfer

For each selected capability: inspect the full source implementation and dependency chain; identify interfaces/data structures/config/runtime/tests/security/license; analyze target architecture and the best integration point; choose direct reuse only when license and architecture allow, otherwise adapt/redesign/reimplement.

- **Runtime:** `build_transfer_plan` via `neuroforge dsi ... --select FEATURE_IDS`; output `INTEGRATION_PLAN.md/json` with license/security gates, implementation steps and verification strategy. The runtime never edits source/target code.
- **Host AI execution:** work under PESM (`14_precision_engineering`), follow target conventions, add tests and regression coverage, then run fresh Quality Gate evidence.
- **Check:** license gate `allowed_with_notice` and clean security review before implementation; unknown/copyleft license blocks automatic transfer; report partial/incomplete work explicitly.
