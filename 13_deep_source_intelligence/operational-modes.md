---
id: DSI-16
type: reference
title: DSI operational modes
description: Use composable modes without restricting deeper investigation.
tags: [dsi]
---

# Operational modes

| Mode | Purpose |
|---|---|
| `understand` | Inventory, structure, relationships and architecture reconstruction |
| `discover` | Complete feature discovery and evaluation catalog |
| `compare` | Source-to-target capability mapping |
| `transfer` | Mapping plus gated transfer plan for selected features |
| `full` | All analyses and artifacts (default) |
| `continuous` | Incremental cached re-analysis with added/removed feature delta |

Modes are composable; the model may always investigate deeper when evidence requires. Use `--mode` with `neuroforge dsi`.
