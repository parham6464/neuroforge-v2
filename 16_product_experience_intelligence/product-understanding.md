---
id: PXI-01
type: reference
title: Universal product understanding
description: Reconstruct product identity, purpose, audience, environment, business context, expected behavior and lifecycle.
tags: [pxi]
---

# Universal product understanding

`pxi.reconstruct_product` detects category (chat/messaging, file manager, API/developer platform, game/interactive, e-commerce, fintech/trading, SaaS/dashboard or unfamiliar), platform (web/fullstack/backend_api/mobile/desktop/CLI), technologies, lifecycle (concept/development/production/maintenance), existing users, multi-actor/concurrency sensitivity, purpose/audience/environment, evaluation dimensions, conventions and research plan. For unfamiliar categories it marks `adaptive_framework: true`, asks for first-principles reconstruction/research and builds product-specific dimensions rather than forcing another category's checklist. Output is evidence-backed with `platform_signals` and source evidence; never treat the first request wording as the entire product definition.
