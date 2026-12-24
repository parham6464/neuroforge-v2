---
id: NF-NATIVE
type: reference
title: Native v2 commands (DSI, PESM, AEAF)
description: Runtime and MCP entry points for Deep Source Intelligence, Precision Engineering & Safe Modification, and Adaptive Exploration & Anti-Fixation.
tags: [dsi, pesm, aeaf, cli, mcp, capabilities]
---
# Native v2 capabilities

These are v2-native additions, not legacy v0.4.1 command names; the legacy coverage map remains unchanged.

| Native CLI | MCP tool | Purpose |
|---|---|---|
| `neuroforge dsi --source SRC [--target TGT] [--mode MODE] [--select IDS] [--out DIR] [--allow-clone] --json` | `dsi` | Static source inventory, AST/lexical structure and graphs, architecture reconstruction, full feature catalog/evaluation, target mapping, gated transfer plan and artifacts |
| `neuroforge pesm scope` / `baseline` / `audit --project P ... --json` | `pesm` | Change-scope map, conventions/impact/production safety, baseline snapshot and diff/scope audit; `verify --pesm-baseline` adds required `scope_audit` |
| `neuroforge aeaf <action> ... --json` | `aeaf` | Persistent exploration state, strategy classification, contextual anti-fixation, independent reasoning/reset, hypothesis/experiment tracking and evidence-gated impossibility |
| `neuroforge pxi brief` / `discover` / `audit` / `validate` / `run --project P --request ... [--measurements JSON] [--out DIR] --json` | `pxi` | Product context, broad opportunity registry/evaluation, evidence-based Product Quality Audit, category-specific validation plan and scoped execution plan |

All four are integrated into `plan` (`dsi`, `pesm`, `aeaf`, `pxi` fields and route maps `NF-14`, `NF-15`, `NF-16`, `NF-17`) and `assist` capabilities. See `13_deep_source_intelligence/CONTEXT.md`, `14_precision_engineering/CONTEXT.md`, `15_adaptive_exploration/CONTEXT.md` and `16_product_experience_intelligence/CONTEXT.md`.
