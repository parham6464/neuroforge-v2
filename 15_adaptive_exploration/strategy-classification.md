---
id: AEAF-02
type: reference
title: Strategy classification and similarity
description: Distinguish parameter tweaks from genuine method/architectural/conceptual changes.
tags: [aeaf]
---

# Strategy classification and similarity

Levels: `parameter`, `tactical`, `method`, `architectural`, `conceptual`, `problem_reformulation`, `independent_alternative`.

`classify_strategy` strips numbers/parameter words to derive a family signature (e.g. RSI period 14 -> 21 and 21 -> 28 share family `rsi` and level `parameter`). `strategy_similarity` compares family + significant tokens. Changing a parameter, timeout or sequence of parameters in one family is not a new strategy family; redesigning a component boundary or reformulating the problem can be. Avoid rigid numeric definitions across domains; supply explicit `family`/`level` when domain context demands it.
