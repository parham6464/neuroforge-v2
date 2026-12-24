---
id: DSI-04
type: reference
title: Architecture reconstruction
description: Reconstruct the actual architecture from source evidence, not documentation alone.
tags: [dsi]
---

# Architecture reconstruction

- **Answer:** subsystems and responsibilities, entry points, communication paths, incoming/outgoing imports, coupling hubs/mutual imports, extension points, reusable components, architectural patterns.
- **Runtime:** `reconstruct_architecture`; output `REPOSITORY_ARCHITECTURE.md/json` plus `architecture.evidence[].refs`.
- **Evidence rule:** each important claim records component, source refs, `evidence_level` and confidence; documentation-only claims stay in the feature catalog as `documentation_only`.
- **Check:** architecture must be useful to another engineer without rereading the whole repository; unexamined runtime/dynamic behavior is listed explicitly.
