---
id: DSI-01
type: reference
title: Source acquisition
description: Acquire local or remote repositories safely and build a reliable source inventory.
tags: [dsi]
---

# Source acquisition

- **Inputs:** local source directory or Git URL, optional explicit `--allow-clone` approval and clone directory.
- **Method:** resolve local paths read-only; remote clones use shallow `git clone` only with explicit approval; the approval is bound to the exact resolved clone destination; never fetch implicitly. Clone caches default to `~/.neuroforge/sources/` and may not be created inside the target project. Record metadata/history when useful, identify languages, frameworks, package managers, build files, entry points, tests, docs, nested repos, submodules, vendored/generated trees and skipped-large/truncated limits.
- **Runtime:** `neuroforge dsi` (`dsi.acquire_source`, `dsi.inventory_source`).
- **Outputs:** `inventory` JSON and `SOURCE_INVENTORY.md/json`; source digest for provenance.
- **Check:** source boundaries and truncation are explicit; documentation is never treated as proof of implementation.
