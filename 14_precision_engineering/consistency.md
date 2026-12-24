---
id: PESM-03
type: reference
title: Architectural and style consistency
description: Preserve code, UI, business logic and convention consistency of the target project.
tags: [pesm]
---

# Consistency

Inspect and follow actual conventions: naming, function/class structure, module boundaries, imports, error handling, validation, logging, annotations, docs, abstraction levels and design patterns. For UI preserve colors, typography, spacing, dimensions, radii, shadows, responsive behavior, interaction, loading/empty/error states, accessibility and navigation. For business logic preserve workflows, state transitions, validation rules, permission boundaries, financial calculations, transactions and invariants.

Runtime evidence: `pesm.detect_conventions` reports observed indentation, naming, quotes, annotations, import style, test framework, UI component style and CSS tokens with source samples. Do not introduce a second design language.
