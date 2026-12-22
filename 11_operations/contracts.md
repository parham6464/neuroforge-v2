---
id: NF-CONTRACTS
type: reference
title: API contracts, OpenAPI and load tests
description: Validate contracts and measured load with authorization and safe targets.
tags: [openapi, loadtest, api]
---
# Contracts and load

- Lint OpenAPI 3 documents for structure, response codes and schema completeness.
- Contract tests must include valid and invalid inputs and check status/body behavior.
- Load tests run only against a local or explicitly authorized non-production target with bounded concurrency and duration.
- Report latency percentiles (p50/p95/p99), error rate and throughput; never sample one request and call it production capacity.
