---
id: DSI-17
type: reference
title: DSI reporting artifacts
description: Write useful, evidence-backed Markdown and JSON artifacts without duplication.
tags: [dsi]
---

# DSI reporting

Artifacts under `~/.neuroforge/dsi/<project-id>/<source-id>/` by default (or `--out`): `SOURCE_INVENTORY`, `REPOSITORY_ARCHITECTURE`, `DEPENDENCY_GRAPH`, `CODE_RELATIONSHIP_GRAPH`, `FEATURE_CATALOG`, `CAPABILITY_EVALUATION`, optional `SOURCE_TO_TARGET_MAPPING`, `INTEGRATION_PLAN`, `IMPLEMENTATION_REPORT`, `VERIFICATION_REPORT`, `LICENSE_AND_PROVENANCE_REPORT` (`.md` + `.json`, graph `.dot`).

Every important conclusion references a source location and evidence level; implementation/verification reports label planned vs executed and never pretend the runtime edited code.

`--out`, `--cache-dir` and remote clone destinations must resolve outside the analyzed source and target project roots (symlink targets included). DSI rejects an in-project artifact/cache path before creating files so its `source_modified=false` and `target_modified=false` guarantees remain true. Use a separate analysis-output directory.
