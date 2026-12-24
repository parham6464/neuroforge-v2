---
id: DSI-14
type: reference
title: Graph intelligence
description: Use evidence-backed graphs for structure, dependencies, calls, inheritance, data flow and feature relationships.
tags: [dsi]
---

# Graph intelligence

- **Graphs:** module dependency graph, class inheritance graph, call graph, basic local data-flow hints, feature-to-module mapping (in feature catalog), source-to-target feature mapping.
- **Outputs:** `DEPENDENCY_GRAPH.dot/json`, `CODE_RELATIONSHIP_GRAPH.dot/json`; optionally `--render-svg` if Graphviz `dot` is installed. Graphviz is only a renderer; edges come from extracted source evidence.
- **Inspection levels:** repository/subsystem/module/class/function via JSON + DOT + source locations; do not invent edges to decorate a graph.
- **Check:** every edge carries kind, file/line where applicable and evidence level; ambiguous calls remain static_inference/external.
