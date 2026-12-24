---
id: NF-17
type: map
title: Product Experience Intelligence (PXI)
description: Understand complete products and real user experience; discover implicit requirements and broad opportunities, run evidence-based Product Quality Audit and real product validation.
tags: [pxi, product, ux, performance, quality-audit, opportunity-discovery, workflow, multi-actor]
---
# 16_product_experience_intelligence - requested features are not a complete product

One job: help NeuroForge understand what a product could and should become, discover implicit product/experience requirements broadly, preserve every meaningful opportunity, and evaluate the actual product experience with evidence rather than only checking that code exists.

Core principle: **Requested Features != Complete Product**. The user's request is the starting point of product understanding, not the boundary of product intelligence.

## Inputs
- Working (this run): target project (optional/new), product request or change request, lifecycle/audience context, real measurements/validation evidence when available
- Reference (every run): `product-understanding.md`
- Reference (every run): `product-research-conventions.md`
- Reference (every run): `opportunity-discovery.md`
- Reference (every run): `completeness-and-ux.md`
- Reference (every run): `performance-intelligence.md`
- Reference (every run): `workflow-and-multi-actor.md`
- Reference (every run): `product-quality-audit.md`
- Reference (every run): `real-product-validation.md`
- Reference (every run): `lifecycle-and-execution.md`
- Reference (every run): `authorization-boundaries.md`
- Reference (every run): `dsi-pesm-aeaf-integration.md`
- Reference (every run): `planner-integration.md`

Do NOT load: every reference when the task only needs one surface; never treat existing playbooks as an exhaustive definition of product intelligence or impose one domain's conventions on another. Do not turn discovery into unauthorized execution.

## Process
1. Reconstruct product context: category, platform, audience, purpose, lifecycle, existing users, multi-actor/concurrency sensitivity, constraints and technologies. For unfamiliar categories build an adaptive framework and research plan instead of forcing a known category.
2. Run `python -m neuroforge pxi discover --project <path> --request "<request>" --json` (or `pxi run`) to discover relevant product opportunities broadly across completeness, UX/interaction states, accessibility, performance, workflow links, reliability/security, concurrency, conventions and lifecycle. Never filter out an opportunity only because it was not explicitly requested or its essentiality is uncertain.
3. Preserve and evaluate every opportunity: user value, product impact, usability, feasibility, dependencies, compatibility, reliability, performance, security, business value, complexity, maintenance, future potential; assign status and explicit essentiality. Keep deferred, uncertain and authorization-gated items in the registry.
4. If deeper source understanding is needed use DSI (`NF-14`); if exploration is stuck or anchored use AEAF (`NF-16`); implement only the selected, justified, authorized scope under PESM (`NF-15`).
5. Run Product Quality Audit: `python -m neuroforge pxi audit --project <path> --request "<request>" [--measurements JSON] --json`. Evaluate engineering, functionality, experience, performance, workflow, reliability/security and data integrity. Label findings `verified_defect`, `suspected_defect` or `unverified_assumption` with evidence, expected vs actual, user impact, root cause and recommended action.
6. Build a category-appropriate validation plan (`pxi validate`), execute it with available real tools/infrastructure, and do not claim experience verified from source-only inspection. Use measurements as baselines and verify optimizations with before/after values.
7. Record the execution plan (`pxi run` writes `PRODUCT_CONTEXT`, `OPPORTUNITY_REGISTRY`, `PRODUCT_AUDIT`, `VALIDATION_PLAN`, `EXECUTION_PLAN`): separate broad discovery from authorized implementation, list deferred/authorization-gated opportunities, and respect explicit user/security/production boundaries.
8. Re-audit after changes and report verified results, deferred opportunities and limitations honestly.

## Outputs
- `PRODUCT_CONTEXT`, `OPPORTUNITY_REGISTRY`, `PRODUCT_AUDIT`, `VALIDATION_PLAN`, `EXECUTION_PLAN` (`.md` + `.json`) under `.neuroforge/pxi/` or `--out`
- Product frame, full opportunity list with evaluation fields/statuses, evidence-based findings, validation plan, scoped execution plan with deferred and authorization-gated items
- Planner `pxi` advice block (compact opportunities, deferred ids, validation methods, principle)

## Check
Broad discovery preserved beyond the initial request; uncertain/deferred opportunities are still present and evaluated, not silently discarded; audit findings distinguish verified/suspected/unverified with evidence; no experience/performance claim without measurement/real validation; authorization boundaries respected; no source modified by PXI runtime; selected changes implemented only through PESM with tests and fresh Quality Gate evidence.
