---
id: NF-STUDIO
type: reference
title: Studio Beta bridge compatibility
description: Exact CLI JSON fields consumed by NeuroForge Studio Beta.
tags: [studio, bridge, compatibility]
---
# Studio Beta integration

Studio's `NeuroForgeBridge` invokes `python -m neuroforge` (or the frozen interceptor) and expects JSON when `--json` is present:

| Method | CLI | Required JSON fields consumed by Studio |
|---|---|---|
| `plan` | `plan --json --project PATH [--mode MODE] -- REQUEST` | `mode`, `intent.mode`, `blueprint.goal`, `blueprint.steps[].title/description`, `blueprint.acceptance_criteria`, `blueprint.risks`, `discovered_requirements[].title/coverage`, `gate.status` |
| `analyze` | `analyze --json --project PATH` | `overview.file_count/symbol_count/edge_count/test_file_count/parse_errors/largest_files`, `architecture.stack/primary_language`, `routes`, `models`, `test_files` |
| `security` | `security --json --project PATH` | `findings[].severity/title/file/line`, `high_or_critical` |
| `verify` | `verify --json --project PATH --label L [--test-cmd C] [--lint-cmd C] [--url U] [--pesm-baseline B]` | `status`, `gate.summary`, `findings`, `evidence_file`, optional `pesm_audit` |
| `impact` | `impact --json --project PATH [--depth N] FILES...` | `risk`, `risk_reasons`, `direct_dependents`, `transitive_dependents`, `affected_tests`, `affected_routes`, `migration_required`, additive `evolution_impact` |
| `deps` | `deps --json --project PATH` | `total_dependencies`, `pinned_dependencies`, `manifests`, `dependencies`, `unresolved_references` |
| `assist` | `assist --json` | `identity`, `cognitive_sovereignty`, `decision_authority`, `assistance_role`, `principles`, `capabilities`, `host_capabilities` |
| `mcp` | `mcp --project PATH` | newline JSON-RPC, 19 tools (14 legacy-compatible + `dsi`, `pesm`, `aeaf`, `pxi`, `ere`), serverInfo name `neuroforge` |
| native | `dsi`, `pesm`, `aeaf`, `pxi`, `ere` | New optional CLI/MCP capabilities; existing fields above remain backward compatible |

Version is read from `neuroforge.__version__` (`2.0.0b1`, displayed as `2.0.0-beta.1`). Studio must still inject a fresh plan+analyze(+security when relevant) on every model prompt. The new `plan` fields (`dsi`, `pesm`, `aeaf`, `pxi`, `ere`) and `impact.evolution_impact` are additive; existing consumers continue to work.
