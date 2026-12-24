---
id: PESM-01
type: reference
title: Change scope intelligence
description: Build the internal change map and separate required, dependent, affected and unrelated components.
tags: [pesm]
---

# Change scope intelligence

Produce a change map containing explicit user requirements, existing implementation, directly involved files, dependent components, potentially affected components, behavior that must remain unchanged, expected new behavior and verification requirements.

Classify components as: directly required, technically dependent, indirectly affected, unrelated. Deep inspection does not grant permission to modify everything. Runtime: `pesm.build_change_map` / `neuroforge pesm scope`.
