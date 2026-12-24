---
id: NF-MCP
type: reference
title: MCP tools
description: The 19 tools exposed by neuroforge mcp over JSON-RPC stdio (14 legacy-compatible tools plus native DSI, PESM, AEAF, PXI and ERE).
tags: [mcp, tools]
---
# MCP stdio tools

`neuroforge mcp --project <path>` speaks newline-delimited JSON-RPC 2.0 (`initialize`, `tools/list`, `tools/call`). The original 14 tool names and shapes remain compatible; five v2-native tools extend them:

| Tool | Backing |
|---|---|
| `plan` | thin planner + Markdown route cards + PESM change map, DSI advisory and AEAF state-aware guidance |
| `analyze` | deterministic project scan |
| `impact` | dependency/route/test impact |
| `verify` | real commands + Quality Gate evidence (optional `pesm_baseline` adds required `scope_audit`) |
| `inspect` | read-only inspection report |
| `repair` | bounded bug-fix mission record (model executes playbook) |
| `improve` | full-engineering mission record (model executes playbook) |
| `resume` | re-inspect project and return saved mission |
| `mission_status` | read `.neuroforge/missions/` state |
| `maturity` | honest lexical/parser and test-runner readiness |
| `memory_search` | search `.neuroforge/memory/` |
| `record_decision` | write an ADR into project memory |
| `tech_recommend` | curated layer/product heuristic matrix |
| `research_latest` | read saved research notes under `.neuroforge/research/` |
| `dsi` | Deep Source Intelligence static analysis, feature catalog, mapping and transfer plan (no source execution) |
| `pesm` | Precision Engineering scope, baseline and audit |
| `aeaf` | Adaptive Exploration state, attempts, anti-fixation, reset/revisit/impossibility |
| `pxi` | Product context, broad opportunity discovery/evaluation, Product Quality Audit, validation plan and scoped execution plan |
| `ere` | Evolution & Release Engineering: version/API/schema/client/deployment inventory, contract compatibility/adapters, migration Expand/Contract analysis, risk/release/rollback/deprecation planning and feature-flag inventory (no production execution) |

The server name in `initialize.result.serverInfo` is `neuroforge`. Each new tool delegates to the same deterministic functions as its CLI command; no source edits are made by `dsi`, `aeaf`, `pxi` or `ere`.
