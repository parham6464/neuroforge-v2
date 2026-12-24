---
id: PESM-05
type: reference
title: Baseline and regression verification
description: Record baseline state before edits and verify existing behavior after edits.
tags: [pesm]
---

# Baseline and regression verification

Before editing, identify and run available baseline checks; record pre-existing failures separately. Capture a hash/metric snapshot with `neuroforge pesm baseline --project P --scope <files>`. After implementing, run directly relevant tests, affected integration tests, regression tests, compatibility/contract checks, migration safety and security/Quality Gate checks.

A baseline is not a source backup: it records hashes and lightweight risk metrics to audit changed/added/deleted files. For new features test both new behavior and preservation of existing behavior; for bug fixes reproduce first if possible.
