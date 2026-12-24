---
id: PXI-06
type: reference
title: Workflow and multi-actor intelligence
description: Analyze complete workflows, relationships and concurrent/multi-actor behavior.
tags: [pxi]
---

# Workflow and multi-actor intelligence

Examine initiation, ownership, authorization, state transitions, dependencies, completion, failure, cancellation, recovery, auditability, notifications, consistency and concurrency. Components may each work while the relationship between them is missing (for example chat messages and tasks exist separately without a conversation/message -> run -> task link).

For multi-user/multi-actor systems evaluate ordering, concurrent requests, duplicates, conflicting updates, race conditions, session isolation, retries/idempotency and conflict resolution. Determine whether an incoming event is a continuation, update, new task, parallel operation or conflict; do not assume every message starts a new execution. Runtime findings expose concurrency concerns and workflow gaps; real concurrency validation remains a planned/executed test, not a source-only claim.
