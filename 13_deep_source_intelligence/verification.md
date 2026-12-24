---
id: DSI-12
type: reference
title: DSI verification
description: Verify static evidence, transfer behavior and regression safety with real checks.
tags: [dsi]
---

# DSI verification

- **Static:** inventory/coverage, parse errors, graph evidence levels, source locations, feature/catalog counts, license/provenance digest.
- **Transfer/implementation:** new behavior tests, edge cases, unchanged existing behavior, target conventions/UI/API/database compatibility, PESM scope audit and `neuroforge verify` PASS.
- **Runtime:** `VERIFICATION_REPORT.md/json` records verified vs not verified; never claim source runtime behavior without an isolated executed probe.
- **Check:** no completion claim without fresh executed evidence; skipped/missing checks stay INCOMPLETE/FAIL.
