---
id: NF-CAPACITY
type: reference
title: Capacity and cost arithmetic
description: Transparent estimates from stated assumptions, never fake precision.
tags: [capacity, cost]
---
# Capacity and cost

- Concurrency estimate: `arrival_rate_per_second * average_service_seconds` (Little's Law).
- DB headroom: connections needed by app workers, background workers, migrations and admin; keep spare capacity for traffic peaks.
- Bandwidth: page weight × requests per second; compare against link capacity.
- RAM: sum measured/capped process RSS plus DB/cache headroom; label unmeasured values as assumptions.
- Cost: use only a dated price catalog supplied by the user; missing prices or currency mismatch produce `unknown`, never zero.
- A load test is required before calling throughput or latency verified.
