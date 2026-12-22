---
id: NF-ROOTCAUSE
type: reference
title: Root-cause discipline
description: Distinguish symptom, trigger and cause.
tags: [debugging, root-cause]
---
# Root cause

A root cause explains why the failure happens, not just where it surfaced. Trace the data/control flow from the failing boundary to the wrong state or decision. Check recent diffs/configuration when relevant. Remove the cause without weakening validation or tests. If the cause is external (network, provider, OS permissions), say so and show the evidence instead of patching around it.
