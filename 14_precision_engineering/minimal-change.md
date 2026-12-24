---
id: PESM-02
type: reference
title: Minimal complete change
description: Use the smallest complete and architecturally correct modification, never incomplete minimalism.
tags: [pesm]
---

# Minimal change principle

- Do not rewrite working modules, redesign unrelated components, replace established patterns, add unnecessary abstractions/dependencies, rename unrelated symbols, reformat unrelated files or perform opportunistic cleanup.
- Do not change public interfaces without a justified requirement.
- Minimal means the smallest **complete** solution; partial behavior is reported as incomplete, never hidden as minimal.
- Additional changes are allowed only under the strict boundary conditions; explain and minimize scope.
