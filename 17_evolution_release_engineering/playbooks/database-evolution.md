# Playbook: Database schema evolution

**Activation:** model/table/column/index/constraint changes or migrations.

1. Run `neuroforge ere schema --project P --json` and inspect operations, risk, reversibility and legacy references.
2. Never drop/rename/retype directly when old application versions or client data may depend on the old structure.
3. Expand: add new nullable/defaulted structure while retaining old columns. Rehearse on a restored production-size copy.
4. Backfill idempotently and dual-write/dual-read where needed; measure locks/duration and validate row counts/checksums.
5. Switch application code; verify old code still tolerates the expanded schema and old clients still work through adapters.
6. Verify zero usage, restore readiness and approval before a separate Contract migration removes the old structure.
7. Record backup/restore, rehearsal and rollback/forward-fix evidence. Do not run production migrations automatically.
