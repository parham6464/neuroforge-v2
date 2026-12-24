---
id: AEAF-03
type: reference
title: Anti-fixation detection
description: Detect unproductive repetition from contextual signals, not attempt count alone.
tags: [aeaf]
---

# Anti-fixation detection

Signals: `strategy_repetition`, `parameter_only_variation`, `no_meaningful_progress`, `same_failure_loop`, `local_variation_only`, `shrinking_search_space`, `ignored_contradiction`, `rejected_hypothesis_reuse_without_new_evidence`, `unsupported_impossibility`, `persistent_blocker`.

`assess_exploration` weighs evidence contextually. Progress metrics or genuinely different strategy levels keep work productive (no reset); repeated family/parameter attempts with the same failure and no improvement trigger DIVERGENT/RESET. A few failures can be productive; many attempts can still be fixation. See `aeaf.assess_exploration` / `neuroforge aeaf evaluate`.
