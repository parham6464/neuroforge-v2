---
id: DSI-07
type: reference
title: Feature discovery
description: Discover the complete feature landscape broadly before evaluating or filtering.
tags: [dsi]
---

# Feature discovery

Discover broadly first, evaluate carefully afterward. Do not limit discovery to features explicitly requested by the user.

- **Sources of evidence:** public modules/classes/functions, routes, CLI subcommands, environment/config flags, optional/plugin loaders, manifests/scripts, models/schemas, tests, docs headings (documentation claims only).
- **Categories:** core, advanced, hidden/configuration, optional/plugin, automation, security, performance, reliability, observability, developer experience, administration, integration, scalability, testing, maintenance, accessibility, UX, data.
- **Runtime:** `discover_features`; output `FEATURE_CATALOG.md/json` with `id`, source locations, modules, evidence and level, `optional`/`hidden` flags; never drop features because they are not essential now.
- **Check:** catalog entries exist for analyzed code modules; documentation-only claims have `verified_in_code: false`.
