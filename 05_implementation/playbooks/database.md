---
id: NF-DATABASE
type: playbook
title: Database and data integrity
description: Constraints, migrations, transactions and disposable test databases.
tags: [database, migration, integrity]
---
# Database playbook

1. Put invariants in the schema where possible: foreign keys, unique constraints, checks, non-null.
2. Migrations are ordered, reversible when practical and tested on a disposable database copy.
3. Never run destructive migrations or reset a real user database without explicit approval and backup.
4. Test against a real SQLite/PostgreSQL instance, not only mocks; assert persisted rows after the request.
5. Check concurrency/duplicate paths for stock, payments, booking slots and unique usernames.
6. Keep test data isolated and clean up only resources created by the test.
