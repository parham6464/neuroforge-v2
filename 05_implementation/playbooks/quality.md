---
id: NF-QUALITY
type: playbook
title: Code quality and review bar
description: Readability, scope discipline, no shortcuts, no false completion.
tags: [quality, review]
---
# Quality bar

- Smallest correct change; preserve surrounding style and comments that explain non-obvious intent.
- No stubs, hardcoded demo values, disabled tests or "TODO later" presented as done.
- Errors are handled at the right layer and surfaced honestly.
- No secrets in source, logs, fixtures or commits.
- Review the actual diff before completion; check for removed assertions, skipped tests, debug prints and unrelated files.
- A confident summary is not evidence.
