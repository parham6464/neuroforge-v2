---
id: PXI-07
type: reference
title: Product Quality Audit
description: Audit the product beyond code correctness with evidence-based findings and honest status labels.
tags: [pxi]
---

# Product Quality Audit

`pxi.quality_audit` / `neuroforge pxi audit` evaluates: engineering (tests presence, security scan, file scale), functionality (requested/discovered coverage, edge cases), experience (states, navigation, accessibility, visual consistency), performance (baseline/bottlenecks), workflow (links/gaps), reliability/security and data integrity.

Every finding includes id, dimension, category, severity, status (`verified_defect`, `suspected_defect`, `unverified_assumption`), title, observation, expected, actual, user_impact, root_cause, recommended_action, evidence and verification_status. Existing or passing unit tests do not prove product completeness (`unit_tests_pass_claim: not_run_by_pxi`, `verified_runtime: false` unless real validation/measurements are separately recorded). Overall status is not_ready/needs_validation/defects_found; never fabricate audit results or claim compliance/runtime verification without evidence.
