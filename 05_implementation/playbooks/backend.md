---
id: NF-BACKEND
type: playbook
title: Backend implementation
description: API, service, auth and validation boundary rules.
tags: [backend, api, validation]
---
# Backend playbook

1. Validate untrusted input at the boundary; never trust prices, roles, IDs or totals from the client.
2. Check authorization on the server for every object, not only "is logged in"; scope queries by owner/tenant.
3. Keep business rules in one home; controllers translate input/output, services decide, repositories persist.
4. Make writes transactional where partial success corrupts state; use idempotency for retried callbacks/commands.
5. Return consistent errors without stack traces, SQL or secret values.
6. Add a negative/authorization test, not only a happy path.
7. Check `../04_impact/CONTEXT.md` before changing a public response shape.
