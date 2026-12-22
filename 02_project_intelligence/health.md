---
id: NF-HEALTH
type: reference
title: Project health dimensions
description: Separate factual dimensions instead of one unexplained score.
tags: [health, evidence]
---
# Health without a magic number

Report dimensions separately: tests present and passing, parse errors, dependency declarations, secret scan, risky patterns, documentation and unverified areas. Never collapse them into one unexplained percentage.

The only aggregate status that matters for completion is the Quality Gate: `PASS`, `FAIL` or `INCOMPLETE`. Every dimension names the command or file that produced it.
