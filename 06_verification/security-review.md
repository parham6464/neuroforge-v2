---
id: NF-SECREVIEW
type: reference
title: Security review
description: Separate confirmed findings, patterns and unknowns.
tags: [security, review]
---
# Security review

Run `python -m neuroforge security --project <path> --json`. Treat each finding as confirmed only after reading the code and checking whether the value is real or a placeholder. Label others `suspected`. A clean regex scan is not proof of no vulnerabilities. Escalate secrets found in tracked files by name/location only; never repeat the value. Critical/high findings block the Quality Gate until fixed or explicitly documented as accepted by the user.
