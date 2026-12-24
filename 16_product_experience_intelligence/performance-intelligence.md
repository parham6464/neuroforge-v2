---
id: PXI-05
type: reference
title: Performance engineering intelligence
description: Treat startup, rendering, pagination, lazy loading and large-list behavior as architectural requirements.
tags: [pxi]
---

# Performance engineering intelligence

Identify relevant dimensions: startup, initial load, navigation latency, rendering, interaction responsiveness, memory/CPU, network, database, background work, scalability, throughput and resource lifecycle. Establish measurable baselines before optimizing; use `measurements` input when available (`startup_ms`, `target_startup_ms`, `render_ms`/`initial_render_ms`, `target_render_ms`, `message_count`, `dom_nodes`). Report actual values only from measurements; no measurements means `static_baseline_only`/`unverified_assumption`, never invented numbers.

`pxi.performance_audit` and `pxi.compare_measurements(before, after)` verify improvement only when both measurements exist, targets are met and no metric regresses. Common techniques: lazy loading, cursor pagination, infinite loading, virtualization/windowing, caching, request dedupe, incremental rendering and background processing.
