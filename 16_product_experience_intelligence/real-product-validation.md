---
id: PXI-08
type: reference
title: Real product validation
description: Select and execute validation methods appropriate to the product; source inspection never verifies lived experience.
tags: [pxi]
---

# Real product validation

`pxi.validation_plan` selects methods by product category: unit/integration tests, browser E2E, accessibility audit, API contract tests, performance benchmarks, load/concurrency tests, security checks, gameplay loop/playtest for games, domain-specific validation for unfamiliar categories, end-to-end workflow simulation and exploratory testing. Each method states why, acceptance checks, evidence availability and `executed: false` until actually run. The runtime returns `claims_experience_verified: false` and lists unverified items; the host AI executes available methods with real tools, records evidence and re-audits. Do not force irrelevant methods onto a product or claim a test passed from static inspection.
