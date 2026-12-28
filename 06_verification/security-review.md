---
id: NF-SECREVIEW
type: reference
title: Security review
description: Separate confirmed findings, patterns and unknowns.
tags: [security, review]
---
# Security review

Run `python -m neuroforge security --project <path> --json`. Treat each finding as confirmed only after reading the code and checking whether the value is real or a placeholder. Label others `suspected`. A clean regex scan is not proof of no vulnerabilities. NeuroForge-managed `.neuroforge` state paths are checked for symlink/junction escapes, including nested artifacts and JSONL lock files; project initialization also rejects a redirected `.neurocode` file. These checks do not provide race-free protection against a same-user process mutating links concurrently and do not replace OS isolation. URL smoke checks reject non-public DNS answers, disable ambient proxies, and pin the validated literal IP to the socket connection while retaining the original hostname for TLS verification; each redirect is validated and pinned independently. Escalate secrets found in tracked files by name/location only; never repeat the value. Critical/high findings block the Quality Gate until fixed or explicitly documented as accepted by the user.
