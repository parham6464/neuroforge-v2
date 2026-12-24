---
id: PESM-04
type: reference
title: Production safety engineering
description: Assume the target is live with real users, data, APIs and operational constraints.
tags: [pesm]
---

# Production safety

- **Database:** preserve records, avoid destructive migrations, check nullability/defaults/constraints/indexes/large-table behavior/transactions/concurrency; plan rollback.
- **API:** preserve contracts, response schemas, auth/permissions and existing clients; consider versioning.
- **UI:** preserve workflows, settings, accessibility and consistent states.
- **Operations:** consider deployment order, worker/web compatibility, cache invalidation, configuration and rollback; avoid downtime unless justified.
- **Boundaries:** never perform destructive production actions without explicit authorization; never assume local development equals production.
- **Runtime:** `production_impacts` in `build_change_map` flags database/API/UI/jobs/security/concurrency/deployment review needs; `production_safety.claims_production_safe` stays false.
