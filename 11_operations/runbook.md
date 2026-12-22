---
id: NF-RUNBOOK
type: reference
title: Operational runbook
description: Pre-checks, deploy, verify, rollback and notify.
tags: [runbook, operations]
---
# Runbook template

1. **Pre-checks**: clean build, tests pass, migrations reviewed, backup done, secrets present, change window/approval recorded.
2. **Deploy**: exact command/artifact, target environment, actor.
3. **Verify**: health endpoint, smoke journey, logs/error rate, data consistency.
4. **Rollback trigger**: concrete error/latency threshold.
5. **Rollback**: exact previous artifact/migration reversal and verification.
6. **Post-deploy**: monitor, record release note, clean temporary artifacts.

A runbook is a plan until actually executed; label unexecuted steps as not run.
