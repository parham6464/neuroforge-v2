---
id: NF-EVIDENCE
type: reference
title: Evidence format
description: What every saved check and final report must contain.
tags: [evidence, reporting]
---
# Evidence format

Evidence files are JSON under `.neuroforge/evidence/` and include: label, timestamp, project path, gate status, checks with status/exit code/duration/output preview, security summary and evidence file path. A final report states: what changed, commands run and results, verified behavior, checks skipped or unavailable, and remaining risks. Keep raw errors in evidence, not cosmetic rewrites.
