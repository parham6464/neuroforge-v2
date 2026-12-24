---
id: DSI-05
type: reference
title: Dependency analysis
description: Reconstruct module, package and external dependency relationships from source and manifests.
tags: [dsi]
---

# Dependency analysis

- **Method:** resolve internal imports with analyzer rules plus runtime manifest inventory (`deps`), list external dependency names without echoing secrets, build module graph edges and reverse-dependency impact.
- **Runtime:** `neuroforge dsi` (`DEPENDENCY_GRAPH.json`, `.dot`), `neuroforge deps`, `neuroforge impact`.
- **Check:** dynamic imports/reflection/external consumers remain unknowns; offline dependency lookup is not a vulnerability verdict.
