# Project Digital Twin (Capability C)
A persisted, evidence-based representation of the project that extends `scan_project` + `impact` instead of duplicating them.

## What it contains
- Nodes: files, symbols, routes, models, tests, config/docs — each with kind, layer and file/line evidence.
- Edges: `imports`, `defines`, `declares_route`, `defines_model`, `tests` (EXTRACTED) and `calls_api`, `uses_model`, `handles_with`, `references_symbol` (INFERRED, lower confidence).
- Confidence and provenance: every edge is `EXTRACTED` (explicit static resolution) or `INFERRED` (heuristic), with a `confidence_score` and evidence text. Never present an inferred edge as verified fact.
- Incremental update: file size+mtime fingerprint diff detects added/modified/removed files, recomputes affected nodes/edges, drops stale edges; >60% changed triggers a full rebuild.
- Staleness: `twin status` compares fresh file stats to the saved fingerprint. Impact reports `stale` + `stale_files` explicitly instead of pretending freshness.

## Commands
- `neuroforge twin build --project P --json` — full/incremental build → `.neuroforge/twin/twin.json` + `SUMMARY.md`.
- `neuroforge twin update --project P --json` — incremental refresh with change counts.
- `neuroforge twin status --project P --json` — staleness, completeness, confidence, blind spots.
- `neuroforge twin query --project P --query "Order" --json` — matching nodes with incoming/outgoing edges.
- `neuroforge twin impact --project P --file src/orders.py --depth 3 --json` — layered impact: routes, models, tests, files, deployment and security-sensitive nodes; separates confirmed (EXTRACTED) from inferred-only dependents.
- MCP tool `twin`; `impact` adds additive `twin_impact`; planner `advanced_capabilities.digital_twin` is a lightweight snapshot.

## Blind spots (always reported)
JS/TS/Dart symbols lexical; frontend→backend links only from literal URLs; model relations inferred from names; call edges name-matched. Database foreign keys require migration inspection.
