---
id: DSI-09
type: reference
title: Capability mapping
description: Compare source capabilities with a target project and identify matches, partial coverage and missing capabilities.
tags: [dsi]
---

# Capability mapping

- **Method:** analyze target features with the same DSI discovery, compare feature families/modules, and report matched/partial/missing with similarity and target evidence.
- **Runtime:** `map_capabilities` via `neuroforge dsi --source SRC --target TARGET`; output `SOURCE_TO_TARGET_MAPPING.md/json`.
- **Check:** static similarity is only a lead, not semantic proof; missing target match is not a reason to reject a valuable feature; conflicts require review.
