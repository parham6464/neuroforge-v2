---
id: NF-SCAN
type: reference
title: Architecture scan rules
description: How to read the lightweight index and where semantic claims need source checks.
tags: [analysis, scan, architecture]
---
# Architecture scan rules

- The runtime index is deterministic and offline. It excludes `.git`, `.venv`, `node_modules`, `dist`, `build`, caches and binary assets.
- Python symbols are parsed with `ast`; JavaScript/TypeScript/Dart symbols are lexical patterns. Treat JS/TS/Dart symbol names as lexical evidence, not compiler-grade type resolution.
- Imports create edges between project files when a relative or package path can be mapped. Edge count is a signpost, not a full call graph.
- Read `00_identity/boundaries.md` before inspecting secrets. Never paste credentials into chat.
- When a parse error appears, report the file and line if available; do not silently discard it.
- If a scan finds no tests, recommend a focused smoke test; do not claim the project has never been tested outside this tree.
