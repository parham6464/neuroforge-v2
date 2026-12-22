---
id: NF-DBTEST
type: reference
title: Database verification
description: Prove persisted state and integrity with disposable real databases.
tags: [database, testing]
---
# Database verification

Use a disposable SQLite file or dedicated test PostgreSQL database. Run the real migration/schema, execute the service/API path and query back rows to assert persisted values, constraints and rollback behavior. Never point tests at the user's production database. Clean up only test-created resources. Duplicate callbacks, concurrent orders and failed uniqueness checks are high-value cases.
