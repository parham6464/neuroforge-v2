---
id: NF-REFACTOR
type: playbook
title: Refactor playbook
description: Behavior-preserving changes verified by characterization tests.
tags: [refactor, quality]
---
# Refactor playbook

1. Establish passing characterization tests before behavior-preserving moves when coverage is weak.
2. Keep refactors separate from behavior changes; make one reason per change set.
3. Prefer deleting duplication and dead code over adding abstraction layers before the second real use.
4. Keep public contracts stable or update every known consumer in the same change.
5. Run tests after each coherent move so a failure points to one cause.
