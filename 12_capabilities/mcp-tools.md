---
id: NF-MCP
type: reference
title: MCP tools
description: The 14 tools exposed by neuroforge mcp over JSON-RPC stdio.
tags: [mcp, tools]
---
# MCP stdio tools

`neuroforge mcp --project <path>` speaks newline-delimited JSON-RPC 2.0 (`initialize`, `tools/list`, `tools/call`). Tool names match v1:

| Tool | Backing |
|---|---|
| `plan` | thin planner + Markdown route cards |
| `analyze` | deterministic project scan |
| `impact` | dependency/route/test impact |
| `verify` | real commands + Quality Gate evidence |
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

The server name in `initialize.result.serverInfo` is `neuroforge`.
