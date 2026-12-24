---
id: AEAF-07
type: reference
title: Learning from failure without blacklisting
description: Preserve useful lessons and scoped exclusions without making failure a permanent limitation.
tags: [aeaf]
---

# Failure learning

Separate lessons learned, assumptions inferred from failure, strategies conclusively ruled out, uncertain strategies and never-tested strategies. A failure scopes out only what was actually tested (e.g. one market/timeframe/dataset or one architecture), not an entire family. A rejected hypothesis can be revisited when new evidence, changed conditions, an invalid previous test or a different interpretation appears. Runtime: `record_experiment` stores `ruled_out_scope` + revisit conditions and never permanently blacklists; `revisit_strategy` reopens with basis and updates confidence.
