---
id: PXI-12
type: reference
title: Planner integration
description: Make PXI influence actual planning and execution decisions, not only generate a report.
tags: [pxi]
---

# Planner integration

`neuroforge plan` includes `NF-17` (for full-engineering work) and a `pxi` block with product category/lifecycle/platform, compact discovered opportunities, deferred ids, authorization-required ids, evaluation dimensions and category-appropriate validation methods. Risks call out `Requested Features != Complete Product`; the blueprint includes the PXI route and acceptance criteria preserve deferred/uncertain opportunities. `pxi run` writes persistent artifacts; `pxi` CLI/MCP exposes brief/discover/audit/validate/run. The host AI should use the PXI block to plan related experience work, preserve out-of-scope opportunities in the final report, and run real validation before claiming product completeness.
