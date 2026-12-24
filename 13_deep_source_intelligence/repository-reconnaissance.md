---
id: DSI-02
type: reference
title: Repository reconnaissance
description: Map repository boundaries, modules, applications, plugins, services and entry points before deep analysis.
tags: [dsi]
---

# Repository reconnaissance

- **Method:** combine inventory with manifest/entry-point signals, directory ownership, test locations and nested repository boundaries; partition large repositories into analyzable modules.
- **Runtime:** `inventory_source`, `analyze_code` (staged: inventory -> per-file parse -> relationship graphs -> evidence annotation).
- **Outputs:** module/file map, language counts, entry points, frameworks, package managers, submodules, skipped/truncated lists.
- **Check:** do not confuse README structure with actual source structure; record unexamined parts and static-analysis limits.
