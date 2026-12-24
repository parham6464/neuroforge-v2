---
id: PXI-10
type: reference
title: Authorization and execution boundaries
description: Respect explicit permissions, safety, legal and operational limits while preserving opportunities.
tags: [pxi]
---

# Authorization and execution boundaries

Broad discovery never authorizes violating explicit instructions, destructive operations, unrelated production behavior changes, unnecessary breaking changes, private-data exposure or unsafe execution. Opportunities that require authorization (production database migration/legacy cleanup, payment/credential/provider changes, destructive or external side effects) are marked `requires_authorization: true` with `execution: requires_authorization`, preserved in the registry and listed in `execution_plan.authorization_requests`; they are never placed in `implementation_now`. Explain the required action and wait for explicit approval. PXI runtime never modifies project source, production data or external services.
