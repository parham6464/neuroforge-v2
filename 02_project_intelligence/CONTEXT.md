---
id: NF-02
type: map
title: Project intelligence
description: Fresh stack, architecture, routes, models and test inventory before advising.
tags: [analysis, architecture, scan]
---
# 02_project_intelligence - see the real project before advising

One job: produce fresh, evidence-backed facts about the target project without editing it.

## Inputs
- Working (this run): the target project tree
- Reference (every run): `stack-signals.md`
- Reference (every run): `architecture-scan.md`
- Reference (every run): `routes-models.md`
- Reference (every run): `health.md`

Do NOT load: every source file into the model. Let the runtime scan and open only files named by findings.

## Process
1. Run `python -m neuroforge analyze --project <path> --json` from the workspace root.
2. Read the JSON fields: file/symbol counts, stack, routes, models, test files, parse errors and largest files.
3. Open only the largest or suspicious files needed to explain a finding; cite `path:line` when claiming behavior.
4. If the scan is partial or skips a language, say which part is lexical or unknown instead of implying semantic certainty.
5. For per-prompt advisory in Studio, treat this scan as primary context and never invent fields the runtime did not return.

## Outputs
- Fresh analysis JSON or an evidence-backed summary
- Explicit unknowns and parse errors

## Check
File/symbol/stack/test numbers come from a run on the current tree; every architectural claim points to a file or is labeled inferred.
