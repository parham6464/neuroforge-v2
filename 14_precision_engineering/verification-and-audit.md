---
id: PESM-06
type: reference
title: Verification and diff audit
description: Require evidence, audit the complete diff and report changes honestly.
tags: [pesm]
---

# Verification and diff audit

A task is not complete because code was written. Distinguish **Implemented**, **Tested**, **Verified**, **Not verified**, **Blocked**. After implementation run `neuroforge pesm audit --project P` and inspect the complete diff. For every changed file answer: why modified, which requirement justifies it, is it directly necessary, does it preserve conventions, could a smaller change achieve it, could it break a consumer, and what evidence proves it works.

Detect accidental edits, unrelated formatting/refactoring, dead code, unused imports/deps, unrequested UI changes and behavior changes. `verify --pesm-baseline` adds a required `scope_audit` check; out-of-scope files, deleted tests, new skips or new debug prints cause failure/review. Never claim production safety solely because local tests passed.
