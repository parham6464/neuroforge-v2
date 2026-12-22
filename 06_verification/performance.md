---
id: NF-PERF
type: reference
title: Performance verification
description: Measure before optimizing; no unmeasured claims.
tags: [performance]
---
# Performance verification

Measure first with a reproducible command or load test. Report sample size, latency percentiles, error rate and environment. N+1 queries, missing indexes, oversized client bundles and blocking work are hypotheses until measured or shown by query plans. Never promise speedup without before/after numbers from the same setup.
